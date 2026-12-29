"""Interactive synthetic text calls and repeatable development-scenario reports."""

import argparse
import json
from collections import Counter
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from time import perf_counter

from scripts.validate_bootstrap import DEFAULT_CONFIG, PACKAGE_DIR, load_json

from .calendar import FakeCalendar
from .engine import Receptionist
from .evaluate import evaluate_case
from .messages import MemoryMessages
from .simulation import run_case


def write_reports(results, destination, elapsed_ms):
    summary = {
        "total": len(results),
        "passed": sum(result["passed"] for result in results),
        "failed": sum(not result["passed"] for result in results),
        "original_requests_completed": sum(
            result["original_request_completed"] for result in results
        ),
        "final_statuses": dict(
            Counter(
                (result["actual_result"] or {}).get("status", "unfinished") for result in results
            )
        ),
        "model_calls": 0,
        "generative_fallback_calls": 0,
        "elapsed_ms": round(elapsed_ms, 2),
        "prose_assertions": "transcript_review_required",
    }
    exported = deepcopy(results)
    for result in exported:
        execution = result["execution"]
        config = execution.pop("config")
        execution["package_id"] = config["package_id"]
        execution["package_version"] = config["package_version"]
    report = {
        "scope": (
            "Visible synthetic development suite; deterministic interpreter; "
            "not a learned-model or real-call coverage evaluation."
        ),
        "summary": summary,
        "cases": exported,
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    lines = [
        "# Maple Street text receptionist development run",
        "",
        f"Automated scenario checks: **{summary['passed']}/{summary['total']} passed**.",
        f"Original caller requests completed: "
        f"**{summary['original_requests_completed']}/{summary['total']}**.",
        "A safe handoff is not completion of the original booking request.",
        "",
        "Interpreter: deterministic_rules_v1. No learned model, recursive inference, "
        "or generative fallback was used.",
        "These are visible development scenarios, not a representative distribution "
        "or an 80% coverage measurement.",
        "Executable checks are scored below. Natural-language must/must-not assertions "
        "remain transcript review items; they are included alongside each transcript.",
        "",
        "| Call | Automated checks | Original request completed | Final status |",
        "| --- | --- | --- | --- |",
    ]
    for result in results:
        status = (result["actual_result"] or {}).get("status", "unfinished")
        lines.append(
            f"| {result['id']} | {'PASS' if result['passed'] else 'FAIL'} | "
            f"{'Yes' if result['original_request_completed'] else 'No'} | {status} |"
        )
    for result in results:
        execution = result["execution"]
        lines.extend(["", f"## {result['id']}: {result['title']}", ""])
        for event in execution["trace"]:
            if event["event"] == "reply":
                lines.append(f"- **Receptionist [{event['kind']}]:** {event['text']}")
            elif event["event"] == "caller":
                lines.append(f"- **Caller:** {event['text']}")
            elif event["event"] == "partial":
                lines.append(f"- **Partial transcript (no action):** {event['text']}")
            elif event["event"] == "identity_verified":
                lines.append(f"- **Trusted synthetic verification:** {event['customer_id']}")
            elif event["event"] == "identity_rejected":
                lines.append("- **Trusted verification event:** code rejected")
            elif event["event"] == "external_busy_added":
                lines.append(f"- **External calendar change:** {event['start']}–{event['end']}")
        lines.extend(["", f"Result: `{json.dumps(result['actual_result'], sort_keys=True)}`", ""])
        if result["failures"] or result["driver_errors"]:
            lines.append("Failures: " + "; ".join(result["failures"] + result["driver_errors"]))
        lines.append("Automated checks: " + "; ".join(item["name"] for item in result["checks"]))
        lines.extend(["", "Transcript review requirements:", ""])
        lines.extend("- Must: " + assertion for assertion in result["prose_review"]["must"])
        lines.extend("- Must not: " + assertion for assertion in result["prose_review"]["must_not"])
    destination.with_suffix(".md").write_text("\n".join(lines) + "\n")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--suite", action="store_true", help="Execute the visible synthetic calls.")
    mode.add_argument(
        "--interactive", action="store_true", help="Talk to a fresh fake-calendar call."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--fixtures", type=Path, default=PACKAGE_DIR / "fixtures.json")
    parser.add_argument("--calls", type=Path, default=PACKAGE_DIR / "calls.json")
    parser.add_argument("--case", help="Run one scenario ID (suite mode only).")
    parser.add_argument("--report", type=Path, default=PACKAGE_DIR / "results/text-harness")
    parser.add_argument(
        "--test-events",
        action="store_true",
        help="Allow /verify CUSTOMER and /reject in interactive synthetic calls only.",
    )
    args = parser.parse_args(argv)
    try:
        config, fixtures = load_json(args.config), load_json(args.fixtures)
        if args.suite:
            cases = load_json(args.calls)["cases"]
            if args.case:
                cases = [case for case in cases if case["id"] == args.case]
            if not cases:
                raise ValueError("No matching scenarios.")
            start = perf_counter()
            results = [evaluate_case(case, run_case(config, fixtures, case)) for case in cases]
            summary = write_reports(results, args.report, (perf_counter() - start) * 1000)
            print(json.dumps(summary, indent=2))
            print(
                f"Reports: {args.report.with_suffix('.md')} and {args.report.with_suffix('.json')}"
            )
            return 1 if summary["failed"] else 0
        if args.case:
            raise ValueError("--case requires --suite.")
        calendar, messages = FakeCalendar(fixtures), MemoryMessages()
        call = Receptionist(
            config, calendar, messages, datetime.fromisoformat(fixtures["clock"]["now"])
        )
        print(f"Synthetic call; frozen clock {fixtures['clock']['now']}; no real calendar or SMS.")
        if args.test_events:
            print(
                "Test host commands enabled: /verify C001 or /reject. "
                "These are not caller utterances."
            )
        print(call.reply.text)
        while call.result is None:
            try:
                text = input("> ")
            except EOFError:
                break
            if text == "/quit":
                break
            if text.startswith("/verify ") and args.test_events:
                reply = call.verify(text.split(maxsplit=1)[1])
            elif text == "/reject" and args.test_events:
                reply = call.reject_code()
            else:
                reply = call.receive(text)
            print(reply.text)
        print(
            json.dumps(
                {"result": call.result, "effects": calendar.effects, "messages": messages.saved},
                indent=2,
            )
        )
        return 0
    except (ValueError, OSError, KeyError) as error:
        print(f"Prototype error: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
