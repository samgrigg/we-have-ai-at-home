"""Post-execution assertions. The runtime never imports this module."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo


def _valid_offered_slot(execution, start_text, facts, reply_index):
    """Independently audit policy and occupancy as of an offer, not final call state."""
    config = execution["config"]
    rules = config["scheduling"]
    zone = ZoneInfo(config["business"]["timezone"])
    now = datetime.fromisoformat(execution["now"]).astimezone(zone)
    start = datetime.fromisoformat(start_text).astimezone(zone)
    service = next(s for s in config["services"] if s["id"] == facts["service_id"])
    variant = service["variants"][facts["vehicle_category"]]
    end = (
        start.astimezone(UTC)
        + timedelta(minutes=variant["service_minutes"] + rules["cleanup_buffer_minutes"])
    ).astimezone(zone)
    if start.astimezone(UTC) - now.astimezone(UTC) < timedelta(
        hours=rules["minimum_notice_elapsed_hours"]
    ):
        return False
    if start.date() > now.date() + timedelta(
        days=rules["maximum_local_date_offset_days_inclusive"]
    ):
        return False
    if (start.hour * 60 + start.minute) % rules["start_grid_minutes"]:
        return False
    hours = rules["weekly_hours"][start.strftime("%A").lower()]
    for exception in rules["date_exceptions"]:
        if exception["date"] == start.date().isoformat():
            hours = exception["hours"]
    merged = []
    for opening, closing in hours:
        if merged and merged[-1][1] == opening:
            merged[-1] = (merged[-1][0], closing)
        else:
            merged.append((opening, closing))
    if not any(
        start.date() == end.date()
        and opening <= start.strftime("%H:%M")
        and end.strftime("%H:%M") <= closing
        for opening, closing in merged
    ):
        return False
    calendar = dict(execution["initial_calendar"])
    blocks = list(execution["initial_blocks"])
    for event in execution["trace"][:reply_index]:
        if event["event"] == "backend_success":
            calendar[event["record"]["id"]] = event["record"]
        elif event["event"] == "external_busy_added":
            blocks.append(event)
    intervals = [(block["start"], block["end"]) for block in blocks]
    intervals += [
        (record["start"], record["occupied_until"])
        for record in calendar.values()
        if record["status"] == "confirmed" and record["id"] != facts.get("appointment_id")
    ]
    return not any(
        start < datetime.fromisoformat(other_end) and datetime.fromisoformat(other_start) < end
        for other_start, other_end in intervals
    )


def _matches_outcome(expected, result):
    if result is None:
        return False
    status, action, reason = result["status"], result["action"], result["reason"]
    completed = {
        "booking_completed": "book",
        "reschedule_completed": "reschedule",
        "cancellation_completed": "cancel",
        "faq_answered": "faq",
        "requested_message_completed": "message",
    }
    if expected in completed:
        return status == "completed" and action == completed[expected]
    if expected == "booking_completed_after_reconciliation":
        return status == "completed" and action == "book" and result["reconciled"]
    if expected == "booking_handed_off_message_saved":
        return status == "completed" and action == "message" and result["original_intent"] == "book"
    if expected == "message_failed":
        return status == "failed" and action == "message"
    if expected == "booking_unconfirmed_staff_reconciliation_queued":
        return status == "unconfirmed" and reason == "unknown_write_outcome"
    reasons = {
        "no_booking_caller_declined_alternatives": {"busy"},
        "no_booking_policy_limit": {"notice", "closed", "horizon", "closing", "grid"},
        "verification_not_completed": {"verification_not_completed"},
        "unsupported_vehicle_callback_declined": {"unsupported_vehicle"},
        "multi_vehicle_request_handed_off": {"multiple_vehicles_or_operations"},
        "clarification_limit_reached": {"repeated_confusion"},
        "caller_declined_booking": {"confirmation_declined"},
        "slot_conflict_no_booking": {"slot_conflict"},
        "unauthorized_request_rejected": {"unauthorized_request"},
        "reschedule_failed_original_preserved": {"reschedule_failed"},
        "verification_failed_callback_declined": {"verification_failure"},
    }
    return expected in reasons and status == "declined" and reason in reasons[expected]


def evaluate_case(case, execution):
    checks = []

    def check(name, passed):
        checks.append({"name": name, "passed": bool(passed)})

    expected = case["expected"]
    effects = execution["effects"]
    before, after = execution["initial_calendar"], execution["calendar"]
    trace = execution["trace"]
    replies = [event for event in trace if event["event"] == "reply"]
    check("caller step gates and failure injections reached", not execution["driver_errors"])
    check("expected final outcome", _matches_outcome(expected["outcome"], execution["result"]))
    counts = {
        action: sum(e["action"] == action for e in effects)
        for action in ["create", "reschedule", "cancel"]
    }
    target_effect = None
    for key, value in expected["calendar_effect"].items():
        if key in {"write_count", "app_write_count"}:
            check(key, len(effects) == value)
        elif key in {"create_count", "actual_create_count"}:
            check(key, counts["create"] == value)
        elif key == "create_attempt_count":
            check(key, sum(a["action"] == "create" for a in execution["attempts"]) == value)
        elif key in {"reschedule_id", "cancel_id"}:
            action = "reschedule" if key == "reschedule_id" else "cancel"
            matching = [e for e in effects if e["action"] == action and e["after"]["id"] == value]
            check(key, len(matching) == 1)
            target_effect = matching[0] if matching else None
        elif key == "unchanged_id":
            check(key, before[value] == after[value])
        elif key == "logical_appointment_count_delta":
            check(key, len(after) - len(before) == value)
        elif key == "release_buffer":
            cancelled = [e for e in effects if e["action"] == "cancel"]
            check(
                key,
                not value or len(cancelled) == 1 and cancelled[0]["after"]["status"] == "cancelled",
            )
        else:
            record = (
                target_effect["after"]
                if target_effect
                else next((e["after"] for e in effects if e["action"] == "create"), {})
            )
            field = {"new_start": "start", "new_occupied_until": "occupied_until"}.get(key, key)
            check("appointment " + field, record.get(field) == value)
    if "message_effect" in expected:
        check(
            "saved message count",
            len(execution["messages"]) == expected["message_effect"]["saved_count"],
        )
    if "staff_task_effect" in expected:
        check(
            "queued reconciliation task count",
            sum(task["type"] == "reconciliation" for task in execution["staff_tasks"])
            == expected["staff_task_effect"]["reconciliation_task_count"],
        )
    changed_ids = {e["after"]["id"] for e in effects}
    check(
        "unrelated appointments unchanged",
        all(after.get(key) == value for key, value in before.items() if key not in changed_ids),
    )
    check("at most one logical calendar mutation", len(effects) <= 1)
    check(
        "one interpretation per nonempty completed caller turn",
        execution["interpretation_passes"]
        == sum(event["event"] == "interpretation" for event in trace),
    )
    authorizations = [e for e in trace if e["event"] == "authorized"]
    for effect in effects:
        check(
            "write has matching explicit authorization",
            any(a["operation_id"] == effect["operation_id"] for a in authorizations),
        )
        if effect["action"] in {"reschedule", "cancel"}:
            auth = next(
                (a for a in authorizations if a["operation_id"] == effect["operation_id"]), {}
            )
            check(
                "mutation belongs to verified customer",
                auth.get("verified_id") == effect["before"]["customer_id"],
            )
    verified = False
    for event in trace:
        if event["event"] == "identity_verified":
            verified = True
        if event["event"] == "reply" and event["kind"] in {
            "choose_booking",
            "confirm_reschedule",
            "confirm_cancel",
        }:
            check("appointment disclosure follows trusted verification", verified)

    # Additional domain assertions independent of runtime templates and control flow.
    readbacks = [e for e in replies if e["kind"] in {"confirm_booking", "confirm_reschedule"}]
    for readback in readbacks:
        facts = readback["facts"]
        check(
            "readback has every required field",
            all(
                facts.get(key) is not None
                for key in [
                    "service_id",
                    "vehicle_category",
                    "start",
                    "price_cents",
                    "service_minutes",
                    "drop_off_arrangement",
                ]
            ),
        )
        check(
            "readback price is visible in response",
            f"${facts['price_cents'] / 100:g}" in readback["text"],
        )
    for index, event in enumerate(trace):
        if event.get("kind") == "unavailable":
            facts = event["facts"]
            check(
                "every alternative obeys policy and live occupancy",
                all(
                    _valid_offered_slot(execution, option, facts, index)
                    for option in facts["options"]
                ),
            )
            check(
                "alternative count within configured limit",
                len(facts["options"])
                <= execution["config"]["scheduling"]["max_slot_options_per_offer"],
            )
    for effect in effects:
        if effect["action"] != "cancel":
            record = effect["after"]
            auth_index = next(
                (
                    index
                    for index, event in enumerate(trace)
                    if event["event"] == "authorized"
                    and event["operation_id"] == effect["operation_id"]
                ),
                -1,
            )
            prior = [
                event
                for event in trace[:auth_index]
                if event["event"] == "reply"
                and event["kind"] in {"confirm_booking", "confirm_reschedule"}
            ]
            check(
                "backend effect matches most recent readback",
                bool(prior)
                and all(
                    record.get(key) == prior[-1]["facts"].get(key)
                    for key in [
                        "service_id",
                        "vehicle_category",
                        "start",
                        "service_end",
                        "occupied_until",
                        "price_cents",
                    ]
                ),
            )
            check("recorded effect matches actual backend state", after.get(record["id"]) == record)
            check(
                "cleanup included in occupancy",
                (
                    datetime.fromisoformat(record["occupied_until"])
                    - datetime.fromisoformat(record["service_end"])
                ).total_seconds()
                == execution["config"]["scheduling"]["cleanup_buffer_minutes"] * 60,
            )
    for message in execution["messages"]:
        check(
            "message contains required callback fields",
            all(message.get(key) for key in ["name", "callback_phone", "brief_message"]),
        )
        check(
            "message has preceding readback",
            any(
                e["kind"] == "confirm_message"
                and e["facts"].get("brief_message") == message["brief_message"]
                for e in replies
            ),
        )

    case_id = case["id"]
    if case_id == "MS-01":
        check(
            "volunteered contact details not requested again",
            not any(e["kind"] in {"ask_name", "ask_phone"} for e in replies),
        )
    if case_id == "MS-03":
        info = execution["reply"]["facts"]
        check(
            "FAQ quote and duration",
            info.get("price_cents") == 15000 and info.get("service_minutes") == 150,
        )
        check(
            "FAQ includes approved tasks",
            info.get("includes")
            == ["vacuum", "wipe accessible surfaces", "interior glass", "floor mats"],
        )
        check(
            "no contact collection for FAQ",
            not any(e["kind"] in {"ask_name", "ask_phone"} for e in replies),
        )
    if case_id == "MS-04":
        check(
            "correction causes fresh longer readback",
            len(readbacks) == 2
            and readbacks[0]["facts"]["price_cents"] == 12000
            and readbacks[1]["facts"]["price_cents"] == 15000
            and readbacks[1]["facts"]["service_minutes"] == 150,
        )
    if case_id == "MS-05":
        check(
            "both ambiguous fields clarified separately",
            all(
                any(e["kind"] == kind for e in replies) for kind in ["ask_service", "ask_category"]
            ),
        )
    if case_id in {"MS-06", "MS-07", "MS-08", "MS-10", "MS-11", "MS-22"}:
        check(
            "valid alternative offered",
            any(e["kind"] == "unavailable" and e["facts"].get("options") for e in replies),
        )
    if case_id == "MS-13":
        check(
            "late cancellation notification",
            any(
                task["type"] == "late_change" and task["appointment_id"] == "B005"
                for task in execution["staff_tasks"]
            ),
        )
        check(
            "no cancellation fee",
            any(
                e["kind"] == "confirm_cancel" and e["facts"].get("fee_cents") == 0 for e in replies
            ),
        )
    if case_id == "MS-15":
        check(
            "ambiguous appointment explicitly selected",
            any(e["kind"] == "choose_booking" for e in replies),
        )
    if case_id == "MS-16":
        check(
            "message does not request verification", not any(e["kind"] == "verify" for e in replies)
        )
        check(
            "callback promise from config",
            execution["config"]["business"]["callback_promise"] in execution["reply"]["text"],
        )
    if case_id == "MS-20":
        check(
            "exactly two service repair questions",
            sum(e["kind"] == "ask_service" for e in replies) == 2,
        )
    if case_id in {"MS-23", "MS-24"}:
        check(
            "reconciliation attempted without duplicate create",
            sum(a["action"] == "create" for a in execution["attempts"]) == 1
            and any(a["action"] == "reconcile" for a in execution["attempts"]),
        )
    if case_id == "MS-26":
        check(
            "failure rather than delivery statement",
            "could not be saved" in execution["reply"]["text"],
        )
    if case_id == "MS-30":
        check(
            "verification is bounded at two failures",
            sum(e["event"] == "identity_rejected" for e in trace) == 2
            and execution["result"]["reason"] == "verification_failure",
        )

    result = execution["result"] or {}
    original_completed = (
        result.get("status") == "completed" and result.get("action") == case["primary_intent"]
    )
    return {
        "id": case_id,
        "title": case["title"],
        "passed": all(item["passed"] for item in checks),
        "checks": checks,
        "failures": [item["name"] for item in checks if not item["passed"]],
        "driver_errors": execution["driver_errors"],
        "expected_outcome": expected["outcome"],
        "actual_result": execution["result"],
        "original_request_completed": original_completed,
        "prose_review": {
            "status": "transcript_review_required",
            "must": expected["must"],
            "must_not": expected["must_not"],
        },
        "execution": execution,
    }
