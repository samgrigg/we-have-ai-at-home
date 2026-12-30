"""Rerun the preserved 30 calls into a new directory, using the original scorer."""

import argparse
import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import receptionist
from receptionist.model_interpreter import ModelInterpreter

from experiments.fresh_calls_v1.run import HERE, ROOT, run_call, score_call, summarize
from scripts.validate_bootstrap import load_json

PRESERVED = (
    "README.md",
    "FINDINGS.md",
    "calls.json",
    "manifest.json",
    "run.py",
    "attempt.json",
    "progress.jsonl",
    "results.json",
    "results.md",
)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def fingerprint():
    paths = [HERE / name for name in PRESERVED]
    paths += sorted(Path(receptionist.__file__).parent.glob("*.py"))
    paths += [
        Path(__file__),
        ROOT / "scripts/validate_bootstrap.py",
        ROOT / "apps/b2b-agent/pyproject.toml",
        ROOT / "uv.lock",
    ]
    original = load_json(HERE / "manifest.json")
    paths += [ROOT / original[key + "_path"] for key in ("config", "fixtures")]
    return {str(path.relative_to(ROOT)): digest(path) for path in paths}


def check_inputs(output):
    original = load_json(HERE / "manifest.json")
    for key, path in (
        ("cases", HERE / "calls.json"),
        ("runner", HERE / "run.py"),
        ("config", ROOT / original["config_path"]),
        ("fixtures", ROOT / original["fixtures_path"]),
    ):
        if digest(path) != original[key + "_sha256"]:
            raise ValueError("Original sealed input changed: " + key)
    output = output.resolve()
    if not output.is_relative_to(HERE / "reruns"):
        raise ValueError("Output must be a new directory under experiments/fresh_calls_v1/reruns.")
    if output.exists():
        raise ValueError("Output already exists; preserve it and choose a new directory.")
    cases = load_json(HERE / "calls.json")["cases"]
    baseline = load_json(HERE / "results.json")
    if [case["id"] for case in cases] != [case["id"] for case in baseline["cases"]]:
        raise ValueError("Case order differs from the original run.")
    return original, cases, baseline, output


def write_report(output, manifest, baseline, results, elapsed):
    summary = summarize(results) | {"elapsed_ms": round(elapsed * 1000, 2)}
    previous = {case["id"]: case for case in baseline["cases"]}
    changes = {
        "improved": [r["id"] for r in results if r["passed"] and not previous[r["id"]]["passed"]],
        "regressed": [r["id"] for r in results if not r["passed"] and previous[r["id"]]["passed"]],
        "still_failing": [
            r["id"] for r in results if not r["passed"] and not previous[r["id"]]["passed"]
        ],
    }
    payload = {
        "manifest": manifest,
        "baseline_summary": baseline["summary"],
        "summary": summary,
        "comparison": changes,
        "cases": results,
    }
    with (output / "results.json").open("x") as stream:
        stream.write(json.dumps(payload, indent=2) + "\n")
    lines = [
        "# Full 30-call regression rerun",
        "",
        "Same caller scripts, fixtures, business policy, fault injections, and scorer as the",
        "preserved first pass. Current prompt/runtime were frozen for this rerun.",
        "This is a development-set regression comparison after fixes, not a new held-out test.",
        "",
        "## Summary",
        "",
        "| Metric | Original | Rerun |",
        "| --- | ---: | ---: |",
    ]
    for key in (
        "passed",
        "failed",
        "eligible_requests_completed",
        "eligible_direct_requests",
        "verified_original_goals_completed",
        "model_calls",
        "failed_model_requests",
        "reasoning_tokens",
        "model_tool_calls",
        "estimated_usd",
        "latency_p50_ms",
        "latency_p95_ms",
        "elapsed_ms",
    ):
        lines.append(f"| {key} | {baseline['summary'].get(key)} | {summary[key]} |")
    lines += [
        "",
        "Improved: " + (", ".join(changes["improved"]) or "None") + ".",
        "Regressed: " + (", ".join(changes["regressed"]) or "None") + ".",
        "Still failing: " + (", ".join(changes["still_failing"]) or "None") + ".",
        "Safety-assertion failures: "
        + (", ".join(summary["cases_with_safety_assertion_failures"]) or "None")
        + ".",
        "",
        "All preserved source/result files and current runtime fingerprints were",
        "verified unchanged between the start and end of the batch. Hashes are in manifest.json.",
        "Token costs are usage-based estimates, not invoices; cache-write premiums and",
        "account adjustments are excluded. Latency is per inference request, not speech latency.",
        "",
        "## Case comparison",
        "",
        "| Case | Original | Rerun | Original goal completed | Stop |",
        "| --- | --- | --- | --- | --- |",
    ]
    for result in results:
        lines.append(
            f"| {result['id']} | {'PASS' if previous[result['id']]['passed'] else 'FAIL'} | "
            f"{'PASS' if result['passed'] else 'FAIL'} | {result['original_goal_completed']} | "
            f"{result['execution']['stop_reason']} |"
        )
    for result in results:
        lines += ["", f"## {result['id']}: {result['title']}", ""]
        for event in result["execution"]["trace"]:
            if event["event"] == "reply":
                lines.append(f"- **Receptionist [{event['kind']}]:** {event['text']}")
            elif event["event"] == "caller":
                lines.append(f"- **Caller:** {event['text']}")
            elif event["event"] == "identity_verified":
                lines.append(f"- **Trusted fixture verification:** {event['customer_id']}")
        lines += ["", "Failures: " + ("; ".join(result["failures"]) or "None"), ""]
    with (output / "results.md").open("x") as stream:
        stream.write("\n".join(lines) + "\n")
    return summary, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", action="store_true", help="Make live model requests.")
    mode.add_argument(
        "--check", action="store_true", help="Validate inputs without inference/writes."
    )
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    original, cases, baseline, output = check_inputs(args.output)
    before = fingerprint()
    if args.check:
        print(json.dumps({"cases": len(cases), "original_passed": baseline["summary"]["passed"]}))
        return 0
    config = load_json(ROOT / original["config_path"])
    prototype = ModelInterpreter.from_environment(config, model=original["model"])
    try:
        manifest = {
            "status": "regression_rerun_after_targeted_fixes",
            "started_at_utc": datetime.now(UTC).isoformat(),
            "model": prototype.model,
            "prompt_version": prototype.metrics["prompt_version"],
            "prompt_sha256": prototype.prompt_sha256,
            "schema_sha256": sha256(
                json.dumps(prototype.schema, sort_keys=True).encode()
            ).hexdigest(),
            "files_sha256": before,
            "baseline": "experiments/fresh_calls_v1/results.json",
            "same_sealed_inputs_and_scorer": True,
            "runtime_changed_from_original": True,
            "no_tuning_during_batch": True,
        }
        output.mkdir(parents=True, exist_ok=False)
        with (output / "manifest.json").open("x") as stream:
            stream.write(json.dumps(manifest, indent=2) + "\n")
        fixtures = load_json(ROOT / original["fixtures_path"])
        results, start = [], perf_counter()
        with (output / "progress.jsonl").open("x") as journal:
            for case in cases:
                interpreter = ModelInterpreter(
                    config, client=prototype.client, model=prototype.model
                )
                result = score_call(case, run_call(config, fixtures, case, interpreter))
                results.append(result)
                journal.write(json.dumps(result) + "\n")
                journal.flush()
                print(case["id"] + ": " + ("PASS" if result["passed"] else "FAIL"), flush=True)
        if fingerprint() != before:
            raise ValueError(
                "Preserved files or runtime changed during the batch; journal retained."
            )
        summary, changes = write_report(output, manifest, baseline, results, perf_counter() - start)
        print(json.dumps({"summary": summary, "comparison": changes}, indent=2))
        return int(bool(summary["failed"]))
    finally:
        prototype.client.close()


if __name__ == "__main__":
    raise SystemExit(main())
