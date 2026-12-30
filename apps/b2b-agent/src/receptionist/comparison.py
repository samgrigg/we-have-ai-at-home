"""Save a reproducible, case-by-case comparison without altering scoring rules."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path


def write_comparison(results, summaries, destination, *, config_path, fixtures_path, calls_path):
    provenance = {
        name + "_sha256": sha256(path.read_bytes()).hexdigest()
        for name, path in [
            ("config", config_path),
            ("fixtures", fixtures_path),
            ("calls", calls_path),
        ]
    }
    sources = sorted(Path(__file__).parent.glob("*.py"))
    provenance["runtime_sha256"] = sha256(
        b"".join(path.name.encode() + path.read_bytes() for path in sources)
    ).hexdigest()
    provenance["recorded_at_utc"] = datetime.now(UTC).isoformat()
    model_metrics = results["model"][0]["execution"]["model_metrics"]
    provenance.update(
        {key: model_metrics[key] for key in ["model", "prompt_version", "prompt_sha256"]}
    )
    cases = []
    for rules, model in zip(results["rules"], results["model"], strict=True):
        if rules["id"] != model["id"]:
            raise ValueError("Comparison scenario IDs differ.")

        def effects(result):
            return [
                {"action": item["action"], "after": item["after"]}
                for item in result["execution"]["effects"]
            ]

        cases.append(
            {
                "id": rules["id"],
                "title": rules["title"],
                "rules_passed": rules["passed"],
                "model_passed": model["passed"],
                "rules_result": rules["actual_result"],
                "model_result": model["actual_result"],
                "model_failures": model["failures"],
                "model_driver_errors": model["driver_errors"],
                "calendar_effects_match": effects(rules) == effects(model),
                "model_calls": model["execution"]["model_calls"],
            }
        )
    payload = {
        "scope": (
            "One run per interpreter on visible development scenarios, "
            "using the recorded prompt and runtime versions."
        ),
        "provenance": provenance,
        **summaries,
        "cases": cases,
        "limitations": [
            "Not held out or representative; "
            "pass rate does not estimate real incoming-call coverage.",
            "Model sees current utterance, task, pending question and business vocabulary, "
            "not the test oracle or calendar.",
            "No automatic retries, repair calls, tools, "
            "recursive inference or second-model fallback.",
            "Cost is a standard-rate estimate from reported tokens, "
            "excluding possible cache-write premiums and account adjustments.",
            "Natural-language response assertions still require transcript review.",
        ],
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.with_suffix(".json").write_text(json.dumps(payload, indent=2) + "\n")
    lines = [
        "# Rule baseline versus one-pass model",
        "",
        "Same business configuration, frozen calendar fixtures, caller scripts, "
        "fault injections, and evaluator.",
        "Prompt and runtime versions are fixed during this run. Model reasoning is disabled.",
        "",
        "| Metric | Rules | Model |",
        "| --- | --- | --- |",
    ]
    for key in [
        "passed",
        "failed",
        "original_requests_completed",
        "model_calls",
        "input_tokens",
        "output_tokens",
        "reasoning_tokens",
        "model_tool_calls",
        "estimated_usd",
        "request_latency_p50_ms",
        "request_latency_p95_ms",
        "elapsed_ms",
    ]:
        lines.append(f"| {key} | {summaries['rules'].get(key)} | {summaries['model'].get(key)} |")
    lines += [
        "",
        "## Cases",
        "",
        "| Call | Rules | Model | Calendar effects match |",
        "| --- | --- | --- | --- |",
    ]
    for case in cases:
        lines.append(
            f"| {case['id']} | {'PASS' if case['rules_passed'] else 'FAIL'} | "
            f"{'PASS' if case['model_passed'] else 'FAIL'} | {case['calendar_effects_match']} |"
        )
    failures = [case for case in cases if case["model_failures"] or case["model_driver_errors"]]
    if failures:
        lines += ["", "## Scenario disagreements", ""]
        for case in failures:
            lines.append(
                "- "
                + case["id"]
                + ": "
                + "; ".join(case["model_failures"] + case["model_driver_errors"])
            )
    lines += ["", "## Limits", ""] + ["- " + item for item in payload["limitations"]]
    lines += ["", "## Provenance", "", "```json", json.dumps(provenance, indent=2), "```"]
    destination.with_suffix(".md").write_text("\n".join(lines) + "\n")
    return payload
