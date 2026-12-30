"""Repeated, independently reset calls using the original scripts and scorer."""

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from receptionist.model_interpreter import ModelInterpreter

from experiments.fresh_calls_v1.rerun import check_inputs, fingerprint
from experiments.fresh_calls_v1.run import HERE as ORIGINAL
from experiments.fresh_calls_v1.run import ROOT, run_call, score_call, summarize
from experiments.reasoning_comparison_v1.run import ComparisonInterpreter
from scripts.validate_bootstrap import load_json

HERE = Path(__file__).resolve().parent


def hashes():
    paths = [
        Path(__file__),
        HERE / "variants.json",
        ROOT / "experiments/reasoning_comparison_v1/run.py",
        ROOT / "apps/b2b-agent/tests/test_nonreasoning_reliability.py",
        ROOT / "apps/b2b-agent/tests/test_model_conversation_live.py",
        ROOT / "apps/b2b-agent/tests/test_reasoning_comparison.py",
    ]
    return fingerprint() | {
        str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest() for p in paths
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument("--suite", choices=["targets", "variants", "full"], default="targets")
    parser.add_argument("--case")
    args = parser.parse_args()
    output = HERE / "runs" / args.output
    if output.exists() or output.resolve().parent != (HERE / "runs").resolve():
        raise ValueError("Choose a new output directory directly under runs.")
    if args.repeats < 1:
        raise ValueError("Repeats must be positive.")
    original, cases, _, _ = check_inputs(ORIGINAL / "reruns/nonreasoning-input-check")
    if args.suite == "targets":
        cases = [c for c in cases if c["id"] in {"FRESH-18", "FRESH-21"}]
    elif args.suite == "variants":
        cases = load_json(HERE / "variants.json")["cases"]
    if args.case:
        cases = [c for c in cases if c["id"] == args.case]
    if not cases:
        raise ValueError("No matching cases.")
    config = load_json(ROOT / original["config_path"])
    fixtures = load_json(ROOT / original["fixtures_path"])
    before = hashes()
    prototype = ModelInterpreter.from_environment(config, model=original["model"])
    try:
        manifest = {
            "started_at_utc": datetime.now(UTC).isoformat(),
            "model": prototype.model,
            "reasoning_effort": "none",
            "prompt_version": prototype.metrics["prompt_version"],
            "prompt_sha256": prototype.prompt_sha256,
            "prompt": prototype.prompt,
            "schema": prototype.schema,
            "cases": cases,
            "repeats": args.repeats,
            "files_sha256": before,
            "retries": 0,
        }
        output.mkdir(parents=True)
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        results = []
        with (output / "progress.jsonl").open("x") as journal:
            for trial in range(1, args.repeats + 1):
                for case in cases:
                    interpreter = ComparisonInterpreter(
                        config, client=prototype.client, effort="none", model=prototype.model
                    )
                    execution = run_call(config, fixtures, case, interpreter)
                    result = score_call(case, execution) | {"trial": trial}
                    results.append(result)
                    journal.write(json.dumps(result) + "\n")
                    journal.flush()
                    print(
                        f"{trial}/{case['id']}: {'PASS' if result['passed'] else 'FAIL'} "
                        f"{result['failures']}",
                        flush=True,
                    )
        if hashes() != before:
            raise ValueError("Sources changed during batch; journal retained.")
        groups = {}
        for case in cases:
            group = [r for r in results if r["id"] == case["id"]]
            groups[case["id"]] = {
                "passed": sum(r["passed"] for r in group),
                "total": len(group),
                "failures": dict(Counter(f for r in group for f in r["failures"])),
            }
        payload = {
            "manifest": manifest,
            "summary": summarize(results),
            "by_case": groups,
            "cases": results,
        }
        (output / "results.json").write_text(json.dumps(payload, indent=2) + "\n")
        print(json.dumps({"by_case": groups, "summary": payload["summary"]}, indent=2))
        return int(any(not r["passed"] for r in results))
    finally:
        prototype.client.close()


if __name__ == "__main__":
    raise SystemExit(main())
