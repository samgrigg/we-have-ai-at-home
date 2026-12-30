"""Interactive synthetic text calls and repeatable development-scenario reports."""

import argparse
import json
from collections import Counter
from copy import deepcopy
from datetime import datetime
from math import ceil
from pathlib import Path
from time import perf_counter

from scripts.validate_bootstrap import DEFAULT_CONFIG, PACKAGE_DIR, load_json

from .calendar import FakeCalendar
from .engine import Receptionist
from .evaluate import evaluate_case
from .messages import MemoryMessages
from .model_interpreter import DEFAULT_MODEL, ModelInterpreter
from .simulation import run_case


def write_reports(results, destination, elapsed_ms):
    metrics = [result["execution"].get("model_metrics", {}) for result in results]
    latencies = sorted(value for item in metrics for value in item.get("latency_ms", []))

    def total(key):
        return sum(item.get(key, 0) for item in metrics)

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
        "interpreters": sorted({result["execution"]["interpreter"] for result in results}),
        "model_calls": sum(result["execution"]["model_calls"] for result in results),
        "failed_model_requests": total("failed_requests"),
        "input_tokens": total("input_tokens"),
        "output_tokens": total("output_tokens"),
        "cached_input_tokens": total("cached_input_tokens"),
        "reasoning_tokens": total("reasoning_tokens"),
        "model_tool_calls": total("model_tool_calls"),
        "missing_usage_requests": total("missing_usage_requests"),
        "estimated_usd": None
        if any(item and item.get("estimated_usd") is None for item in metrics)
        else sum(item.get("estimated_usd", 0) for item in metrics),
        "request_latency_p50_ms": latencies[ceil(len(latencies) * 0.50) - 1] if latencies else None,
        "request_latency_p95_ms": latencies[ceil(len(latencies) * 0.95) - 1] if latencies else None,
        "one_request_per_interpreted_turn": all(
            not item["execution"]["model_calls"]
            or item["execution"]["model_calls"] == item["execution"]["interpretation_passes"]
            for item in results
        ),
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
            "Visible synthetic development suite; "
            "not a representative real-call coverage evaluation."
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
        "Interpreter: " + ", ".join(summary["interpreters"]) + ".",
        f"Model requests: {summary['model_calls']}; "
        f"reasoning tokens: {summary['reasoning_tokens']}; "
        f"estimated token cost: ${summary['estimated_usd']}.",
        "No recursive calls, tool-enabled inference, or generative fallback was used.",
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
    parser.add_argument("--report", type=Path)
    parser.add_argument("--interpreter", choices=["model", "rules"], default="model")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument(
        "--compare", action="store_true", help="Run both interpreters on identical calls."
    )
    parser.add_argument(
        "--test-events",
        action="store_true",
        help="Allow /verify CUSTOMER and /reject in interactive synthetic calls only.",
    )
    args = parser.parse_args(argv)
    args.report = args.report or PACKAGE_DIR / "results" / (
        "interpreter-comparison"
        if args.compare
        else "model-harness"
        if args.interpreter == "model"
        else "text-harness"
    )
    model_client = None
    try:
        config, fixtures = load_json(args.config), load_json(args.fixtures)
        if args.compare and not args.suite:
            raise ValueError("--compare requires --suite.")
        if args.interpreter == "model" or args.compare:
            prototype = ModelInterpreter.from_environment(config, model=args.model)
            model_client = prototype.client

        def new_interpreter(mode):
            return (
                ModelInterpreter(config, client=model_client, model=args.model)
                if mode == "model"
                else None
            )

        if args.suite:
            cases = load_json(args.calls)["cases"]
            if args.case:
                cases = [case for case in cases if case["id"] == args.case]
            if not cases:
                raise ValueError("No matching scenarios.")
            all_results, summaries = {}, {}
            modes = ["rules", "model"] if args.compare else [args.interpreter]
            for mode in modes:
                start = perf_counter()
                results = []
                for case in cases:
                    execution = run_case(config, fixtures, case, interpreter=new_interpreter(mode))
                    result = evaluate_case(case, execution)
                    results.append(result)
                    print(
                        f"{mode} {case['id']}: {'PASS' if result['passed'] else 'FAIL'}", flush=True
                    )
                destination = (
                    args.report.parent / (args.report.name + "-" + mode)
                    if args.compare
                    else args.report
                )
                summaries[mode] = write_reports(
                    results, destination, (perf_counter() - start) * 1000
                )
                all_results[mode] = results
            if args.compare:
                from .comparison import write_comparison

                write_comparison(
                    all_results,
                    summaries,
                    args.report,
                    config_path=args.config,
                    fixtures_path=args.fixtures,
                    calls_path=args.calls,
                )
            summary = summaries["model"] if args.compare else summaries[args.interpreter]
            print(json.dumps(summary, indent=2))
            print(
                f"Reports: {args.report.with_suffix('.md')} and {args.report.with_suffix('.json')}"
            )
            return 1 if summary["failed"] else 0
        if args.case:
            raise ValueError("--case requires --suite.")
        calendar, messages = FakeCalendar(fixtures), MemoryMessages()
        call = Receptionist(
            config,
            calendar,
            messages,
            datetime.fromisoformat(fixtures["clock"]["now"]),
            interpreter=new_interpreter(args.interpreter),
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
    finally:
        if model_client is not None:
            model_client.close()


if __name__ == "__main__":
    raise SystemExit(main())
