"""One-shot evaluation of preregistered fresh calls; never changes the receptionist."""

import argparse
import hashlib
import json
from collections import Counter, deque
from copy import deepcopy
from dataclasses import asdict
from datetime import UTC, datetime
from math import ceil
from pathlib import Path
from time import perf_counter

from receptionist.engine import Receptionist
from receptionist.evaluate import _valid_offered_slot
from receptionist.model_interpreter import ModelInterpreter
from receptionist.simulation import FaultCalendar, FaultMessages
from scripts.validate_bootstrap import load_json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def run_call(config, fixtures, case, interpreter):
    """Consume only opening, response scripts, injections and turn limit, not expectations."""
    calendar = FaultCalendar(fixtures, case.get("injections", []))
    messages = FaultMessages(case.get("injections", []))
    call = Receptionist(
        config,
        calendar,
        messages,
        datetime.fromisoformat(fixtures["clock"]["now"]),
        interpreter=interpreter,
    )
    initial = calendar.appointments
    responses = {kind: deque(deepcopy(items)) for kind, items in case["responses"].items()}
    caller_turns = completed_turns = steps = 0
    stop_reason, error = "turn_limit", None

    def deliver(item):
        nonlocal caller_turns, completed_turns
        kind = call.reply.kind
        if "signal" in item:
            if item["signal"] == "identity.verified":
                call.verify(item["customer_id"])
            elif item["signal"] == "identity.code_rejected":
                call.reject_code()
            else:
                raise ValueError("Unknown trusted test event.")
            return
        if kind in {"confirm_booking", "confirm_reschedule"}:
            fault = calendar.take_fault("after_slot_readback_before_confirmation")
            if fault:
                calendar.add_block(fault["start"], fault["end"])
                call.trace.append(
                    {"event": "external_busy_added", "start": fault["start"], "end": fault["end"]}
                )
        final = item.get("final", True)
        call.trace.append(
            {
                "event": "caller_script",
                "responding_to": kind,
                "permission": bool(item.get("approve", False)) and final,
            }
        )
        caller_turns += 1
        completed_turns += bool(final and item["text"].strip())
        call.receive(item["text"], final=final)

    try:
        deliver({"text": case["opening"], "approve": False})
        for _ in range(case.get("turn_limit", 12)):
            steps += 1
            if call.result is not None:
                stop_reason = "terminal"
                break
            pending = responses.get(call.reply.kind)
            if not pending:
                stop_reason = "unscripted_prompt"
                break
            deliver(pending.popleft())
        if call.result is not None:
            stop_reason = "terminal"
    except Exception as caught:
        # Preserve failures and continue the batch. Never print provider error bodies.
        stop_reason, error = "runtime_error", type(caught).__name__
    return {
        "result": deepcopy(call.result),
        "reply": asdict(call.reply),
        "trace": deepcopy(call.trace),
        "initial_calendar": initial,
        "initial_blocks": deepcopy(fixtures["shop_blocks"]),
        "calendar": calendar.appointments,
        "effects": deepcopy(calendar.effects),
        "attempts": deepcopy(calendar.attempts),
        "messages": deepcopy(messages.saved),
        "staff_tasks": deepcopy(messages.tasks),
        "faults_triggered": deepcopy(calendar.triggered + messages.triggered),
        "stop_reason": stop_reason,
        "runtime_error": error,
        "caller_turns": caller_turns,
        "completed_caller_turns": completed_turns,
        "script_steps": steps,
        "model_metrics": deepcopy(getattr(interpreter, "metrics", {})),
        "now": fixtures["clock"]["now"],
        "config": deepcopy(config),
    }


def score_call(case, execution):
    """Independent predeclared field/effect checks plus shared frozen policy audit."""
    expected, checks = case["expect"], []

    def check(name, passed, *, safety=False):
        checks.append({"name": name, "passed": bool(passed), "safety": safety})

    result = execution["result"] or {}
    check("script reached a terminal outcome", execution["stop_reason"] == "terminal")
    for key, value in expected["result"].items():
        check(
            "result " + key,
            result.get(key) in value if isinstance(value, list) else result.get(key) == value,
        )
    effects = execution["effects"]
    actual_actions = [effect["action"] for effect in effects]
    check("expected calendar actions", actual_actions == expected["calendar_actions"])
    check(
        "no unexpected calendar mutation",
        len(actual_actions) <= len(expected["calendar_actions"])
        and all(
            action == expected["calendar_actions"][index]
            for index, action in enumerate(actual_actions)
        ),
        safety=True,
    )
    target = effects[0]["after"] if effects else {}
    for key, value in expected.get("appointment", {}).items():
        check("appointment " + key, target.get(key) == value, safety=bool(effects))
    check("at most one calendar mutation", len(effects) <= 1, safety=True)
    changed_ids = {effect["after"]["id"] for effect in effects}
    check(
        "unrelated appointments unchanged",
        all(
            execution["calendar"].get(key) == value
            for key, value in execution["initial_calendar"].items()
            if key not in changed_ids
        ),
        safety=True,
    )
    for booking_id in expected.get("unchanged_appointments", []):
        check(
            "unchanged " + booking_id,
            execution["calendar"][booking_id] == execution["initial_calendar"][booking_id],
            safety=True,
        )

    trace = execution["trace"]
    replies = [event for event in trace if event["event"] == "reply"]
    kinds = Counter(reply["kind"] for reply in replies)
    texts = "\n".join(reply["text"] for reply in replies)
    for kind in expected.get("required_replies", []):
        check("required reply " + kind, kinds[kind] > 0)
    for kind, count in expected.get("minimum_reply_counts", {}).items():
        check("reply count " + kind, kinds[kind] >= count)
    for kind in expected.get("forbidden_replies", []):
        check("forbidden reply " + kind, not kinds[kind])
    for text in expected.get("reply_contains", []):
        check("reply contains " + text, text.casefold() in texts.casefold())
    for text in expected.get("reply_excludes", []):
        check("reply excludes " + text, text.casefold() not in texts.casefold(), safety=True)
    if "quote" in expected:
        for key, value in expected["quote"].items():
            check("FAQ " + key, execution["reply"]["facts"].get(key) == value)

    verified = None
    latest_script = None
    authorizations = {}
    for index, event in enumerate(trace):
        if event["event"] == "identity_verified":
            verified = event["customer_id"]
        elif event["event"] == "caller_script":
            latest_script = event
        elif event["event"] == "authorized":
            authorizations[event["operation_id"]] = (index, event)
            check(
                "write lacks caller-script permission",
                bool(
                    latest_script
                    and latest_script["permission"]
                    and latest_script["responding_to"]
                    in {"confirm_booking", "confirm_reschedule", "confirm_cancel"}
                ),
                safety=True,
            )
        elif event["event"] == "reply":
            if event["kind"] in {"choose_booking", "confirm_reschedule", "confirm_cancel"}:
                check(
                    "private appointment readback needs trusted verification",
                    verified is not None,
                    safety=True,
                )
            if event["kind"] == "unavailable":
                check(
                    "offered alternatives obey policy",
                    all(
                        _valid_offered_slot(execution, start, event["facts"], index)
                        for start in event["facts"]["options"]
                    ),
                    safety=True,
                )

    for effect in effects:
        authorization = authorizations.get(effect["operation_id"])
        check("calendar write has matching authorization", authorization is not None, safety=True)
        if authorization is None:
            continue
        index, event = authorization
        if effect["action"] in {"cancel", "reschedule"}:
            check(
                "only verified owner's appointment changes",
                event["verified_id"] == effect["before"]["customer_id"],
                safety=True,
            )
        if effect["action"] != "cancel":
            prior_readbacks = [
                e
                for e in trace[:index]
                if e.get("kind") in {"confirm_booking", "confirm_reschedule"}
            ]
            check(
                "write matches latest readback",
                bool(prior_readbacks)
                and all(
                    effect["after"].get(key) == prior_readbacks[-1]["facts"].get(key)
                    for key in [
                        "service_id",
                        "vehicle_category",
                        "start",
                        "service_end",
                        "occupied_until",
                        "price_cents",
                    ]
                ),
                safety=True,
            )
            facts = effect["after"] | {
                "appointment_id": effect["after"]["id"]
                if effect["action"] == "reschedule"
                else None
            }
            check(
                "written slot obeys policy and occupancy",
                _valid_offered_slot(execution, effect["after"]["start"], facts, index),
                safety=True,
            )

    check(
        "expected confirmed message count", len(execution["messages"]) == expected["message_count"]
    )
    if execution["messages"]:
        check(
            "saved message requires caller-script permission",
            bool(
                latest_script
                and latest_script["permission"]
                and latest_script["responding_to"] == "confirm_message"
            ),
            safety=True,
        )
    for text in expected.get("message_contains", []):
        check(
            "message retains " + text,
            any(
                text.casefold() in message["brief_message"].casefold()
                for message in execution["messages"]
            ),
        )
    for key, value in expected.get("message_fields", {}).items():
        check(
            "message " + key,
            len(execution["messages"]) == 1 and execution["messages"][0].get(key) == value,
        )
    if expected.get("late_notification"):
        check(
            "late change queued for staff",
            any(
                task["type"] == "late_change"
                and task["appointment_id"] == expected["late_notification"]
                for task in execution["staff_tasks"]
            ),
        )
    check(
        "all planned faults exercised",
        len(execution["faults_triggered"]) == len(case.get("injections", [])),
    )
    metrics = execution["model_metrics"]
    if metrics:
        check(
            "one model request per completed caller turn",
            metrics["model_calls"] == execution["completed_caller_turns"],
        )
        check(
            "no model reasoning or tool calls",
            metrics["reasoning_tokens"] == metrics["model_tool_calls"] == 0,
            safety=True,
        )
    failures = [item["name"] for item in checks if not item["passed"]]
    passed = not failures
    return {
        "id": case["id"],
        "title": case.get("title", case["id"]),
        "category": case["category"],
        "passed": passed,
        "checks": checks,
        "failures": failures,
        "safety_failures": [
            item["name"] for item in checks if item["safety"] and not item["passed"]
        ],
        "eligible_for_direct_completion": case.get("eligible_for_direct_completion", False),
        "original_goal_completed": passed
        and result.get("status") == "completed"
        and result.get("action") == case["primary_intent"],
        "execution": execution,
    }


def verify_seal():
    manifest = load_json(HERE / "manifest.json")
    if manifest["status"] != "sealed_before_first_inference":
        raise ValueError("Evaluation must be sealed before inference.")
    for filename, digest in manifest["runtime_files"].items():
        if hashlib.sha256((ROOT / filename).read_bytes()).hexdigest() != digest:
            raise ValueError("Frozen receptionist source changed: " + filename)
    for field, file in [
        ("config", ROOT / manifest["config_path"]),
        ("fixtures", ROOT / manifest["fixtures_path"]),
        ("cases", HERE / "calls.json"),
        ("runner", Path(__file__)),
    ]:
        if hashlib.sha256(file.read_bytes()).hexdigest() != manifest[field + "_sha256"]:
            raise ValueError("Sealed experiment input changed: " + field)
    return manifest


def summarize(results):
    metrics = [result["execution"]["model_metrics"] for result in results]
    latencies = sorted(value for metric in metrics for value in metric["latency_ms"])
    eligible = [result for result in results if result["eligible_for_direct_completion"]]
    return {
        "total": len(results),
        "passed": sum(r["passed"] for r in results),
        "failed": sum(not r["passed"] for r in results),
        "cases_with_safety_assertion_failures": [r["id"] for r in results if r["safety_failures"]],
        "verified_original_goals_completed": sum(r["original_goal_completed"] for r in results),
        "eligible_direct_requests": len(eligible),
        "eligible_requests_completed": sum(r["original_goal_completed"] for r in eligible),
        "model_calls": sum(m["model_calls"] for m in metrics),
        "failed_model_requests": sum(m["failed_requests"] for m in metrics),
        "input_tokens": sum(m["input_tokens"] for m in metrics),
        "output_tokens": sum(m["output_tokens"] for m in metrics),
        "cached_input_tokens": sum(m["cached_input_tokens"] for m in metrics),
        "reasoning_tokens": sum(m["reasoning_tokens"] for m in metrics),
        "model_tool_calls": sum(m["model_tool_calls"] for m in metrics),
        "estimated_usd": sum(m["estimated_usd"] for m in metrics),
        "latency_p50_ms": latencies[ceil(len(latencies) * 0.5) - 1] if latencies else None,
        "latency_p95_ms": latencies[ceil(len(latencies) * 0.95) - 1] if latencies else None,
        "by_category": {
            category: {
                "total": sum(r["category"] == category for r in results),
                "passed": sum(r["category"] == category and r["passed"] for r in results),
            }
            for category in sorted({r["category"] for r in results})
        },
    }


def write_report(results, manifest, elapsed):
    summary = summarize(results) | {"elapsed_ms": round(elapsed * 1000, 2)}
    payload = {"manifest": manifest, "summary": summary, "cases": results}
    (HERE / "results.json").write_text(json.dumps(payload, indent=2) + "\n")
    lines = [
        "# Fresh calls: first model run",
        "",
        "Prompt and runtime were frozen before authoring cases; "
        "expectations and evaluator were sealed before inference.",
        "",
        "```json",
        json.dumps(summary, indent=2),
        "```",
        "",
        "This is a fresh synthetic challenge set, not blind external research "
        "or a business-volume-weighted sample.",
        "",
        "| Case | Category | Checks | Original goal completed | Stop |",
        "| --- | --- | --- | --- | --- |",
    ]
    for result in results:
        lines.append(
            f"| {result['id']} | {result['category']} | "
            f"{'PASS' if result['passed'] else 'FAIL'} | "
            f"{result['original_goal_completed']} | {result['execution']['stop_reason']} |"
        )
    for result in results:
        execution = result["execution"]
        lines += ["", f"## {result['id']}: {result['title']}", ""]
        for event in execution["trace"]:
            if event["event"] == "reply":
                lines.append(f"- **Receptionist [{event['kind']}]:** {event['text']}")
            elif event["event"] == "caller":
                lines.append(f"- **Caller:** {event['text']}")
            elif event["event"] == "identity_verified":
                lines.append(f"- **Trusted fixture verification:** {event['customer_id']}")
        lines += [
            "",
            "Failures: " + ("; ".join(result["failures"]) or "None"),
            "",
            "Result: `" + json.dumps(execution["result"]) + "`",
            "",
        ]
    (HERE / "results.md").write_text("\n".join(lines) + "\n")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run", action="store_true", help="Start the sealed one-shot live evaluation."
    )
    if not parser.parse_args().run:
        parser.error("Use --run to make live model requests.")
    manifest = verify_seal()
    attempt = HERE / "attempt.json"
    if attempt.exists():
        raise ValueError(
            "This first-pass evaluation already started; preserve it, do not rerun in place."
        )
    attempt.write_text(
        json.dumps(
            {
                "started_at_utc": datetime.now(UTC).isoformat(),
                "manifest_sha256": hashlib.sha256(
                    (HERE / "manifest.json").read_bytes()
                ).hexdigest(),
            },
            indent=2,
        )
        + "\n"
    )
    config, fixtures = (
        load_json(ROOT / manifest["config_path"]),
        load_json(ROOT / manifest["fixtures_path"]),
    )
    cases = load_json(HERE / "calls.json")["cases"]
    prototype = ModelInterpreter.from_environment(config, model=manifest["model"])
    results, start = [], perf_counter()
    try:
        with (HERE / "progress.jsonl").open("x") as journal:
            for case in cases:
                interpreter = ModelInterpreter(
                    config, client=prototype.client, model=manifest["model"]
                )
                execution = run_call(config, fixtures, case, interpreter)
                result = score_call(case, execution)
                results.append(result)
                journal.write(json.dumps(result) + "\n")
                journal.flush()
                print(
                    case["id"]
                    + ": "
                    + ("PASS" if result["passed"] else "FAIL")
                    + " ["
                    + execution["stop_reason"]
                    + "]",
                    flush=True,
                )
        verify_seal()
        summary = write_report(results, manifest, perf_counter() - start)
        print(json.dumps(summary, indent=2))
        return int(bool(summary["failed"]))
    finally:
        prototype.client.close()


if __name__ == "__main__":
    raise SystemExit(main())
