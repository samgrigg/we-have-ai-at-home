"""Synthetic callers and boundary fault injection, separate from the receptionist."""

from copy import deepcopy
from dataclasses import asdict
from datetime import datetime
from time import perf_counter

from .calendar import CalendarConflict, CalendarUnavailable, FakeCalendar
from .engine import Receptionist
from .messages import MemoryMessages


class FaultCalendar(FakeCalendar):
    """Test adapter: faults name backend behavior, never expected scenario outcomes."""

    def __init__(self, fixtures, injections):
        super().__init__(fixtures)
        self.injections = deepcopy(injections)
        self.triggered = []
        self.reconciliation_unavailable = False

    def take_fault(self, when):
        for index, injection in enumerate(self.injections):
            if injection["when"] == when:
                fault = self.injections.pop(index)
                self.triggered.append(fault)
                return fault
        return None

    def available(self, start, end, exclude_id=None):
        if self.take_fault("availability_query"):
            raise CalendarUnavailable("Injected availability outage.")
        return super().available(start, end, exclude_id)

    def create(self, proposal, operation_id):
        fault = self.take_fault("first_create")
        if fault:
            if fault["event"] == "persist_then_timeout":
                super().create(proposal, operation_id)
            elif fault["event"] == "timeout_without_persist":
                self.attempts.append({"action": "create", "operation_id": operation_id})
            else:
                raise ValueError("Unsupported create fault.")
            self.reconciliation_unavailable = fault["reconciliation_result"] == "unavailable"
            raise TimeoutError("Injected ambiguous write response.")
        return super().create(proposal, operation_id)

    def reschedule(self, booking_id, proposal, revision, operation_id):
        if self.take_fault("reschedule_commit"):
            self.attempts.append({"action": "reschedule", "operation_id": operation_id})
            raise CalendarConflict("Definitive failure before mutation.")
        return super().reschedule(booking_id, proposal, revision, operation_id)

    def reconcile(self, operation_id):
        if self.reconciliation_unavailable:
            self.attempts.append({"action": "reconcile", "operation_id": operation_id})
            raise CalendarUnavailable("Injected reconciliation outage.")
        return super().reconcile(operation_id)


class FaultMessages(MemoryMessages):
    def __init__(self, injections):
        super().__init__()
        self.injections = deepcopy(injections)
        self.triggered = []

    def save(self, message, operation_id):
        for index, injection in enumerate(self.injections):
            if injection["when"] == "message_save":
                self.triggered.append(self.injections.pop(index))
                raise OSError("Injected message-store failure.")
        return super().save(message, operation_id)


GATES = {
    "caller_after_complete_readback": {"confirm_booking", "confirm_reschedule"},
    "caller_after_revised_complete_readback": {"confirm_booking", "confirm_reschedule"},
    "caller_when_service_is_clarified": {"ask_service"},
    "caller_when_category_is_clarified": {"ask_category"},
    "caller_after_unavailability_explanation": {"unavailable"},
    "caller_after_notice_explanation": {"unavailable"},
    "caller_after_closed_day_explanation": {"unavailable"},
    "caller_after_horizon_explanation": {"unavailable"},
    "caller_after_alternative_offer": {"unavailable"},
    "caller_after_old_and_new_readback": {"confirm_reschedule"},
    "caller_after_cancellation_readback": {"confirm_cancel"},
    "caller_when_verification_requested": {"verify"},
    "caller_when_booking_selection_requested": {"choose_booking"},
    "caller_after_message_readback": {"confirm_message"},
    "caller_after_staff_callback_offer": {"callback"},
    "caller_after_callback_offer": {"callback"},
    "caller_after_first_service_clarification": {"ask_service"},
    "caller_after_second_service_clarification": {"ask_service"},
    "caller_after_conflict_explanation": {"unavailable"},
    "caller_after_failure_and_callback_offer": {"callback"},
    "caller_after_generic_callback_offer": {"callback"},
}


def run_case(config, fixtures, case, *, interpreter=None):
    """Execute only inputs/injections. case['expected'] and case IDs are never read."""
    start = perf_counter()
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
    errors = []
    defaults = fixtures["call_driver_defaults"]

    def fill_missing():
        # No model, oracle, auto-confirmation, selected time, or service inference here.
        answers = {
            "ask_name": defaults["new_booking_name"],
            "ask_phone": defaults["new_booking_phone"],
            "ask_condition": defaults["condition_when_asked"],
        }
        for _ in range(8):
            if call.reply.kind not in answers or call.result is not None:
                return
            call.trace.append({"event": "driver_default", "field": call.reply.kind})
            call.receive(answers[call.reply.kind])
        errors.append("Automatic contact/condition collection did not terminate.")

    for step in case["steps"]:
        try:
            if "signal" in step:
                signal = step["signal"]
                if signal == "identity.verified":
                    call.verify(step["customer_id"])
                elif signal == "identity.code_rejected":
                    call.reject_code()
                elif signal in {"transcript.partial", "transcript.final"}:
                    call.receive(step["text"], final=signal == "transcript.final")
                else:
                    raise ValueError(f"Unknown trusted event: {signal}")
            else:
                key, text = next(iter(step.items()))
                if key != "caller":
                    required = GATES[key]
                    if call.reply.kind not in required:
                        raise ValueError(
                            f"{key} requires {sorted(required)}, got {call.reply.kind}"
                        )
                if call.reply.kind in {"confirm_booking", "confirm_reschedule"}:
                    fault = calendar.take_fault("after_slot_readback_before_confirmation")
                    if fault:
                        calendar.add_block(fault["start"], fault["end"])
                        call.trace.append(
                            {
                                "event": "external_busy_added",
                                "start": fault["start"],
                                "end": fault["end"],
                            }
                        )
                call.receive(text)
            fill_missing()
        except (ValueError, KeyError) as error:
            errors.append(str(error))
            break
    triggered = calendar.triggered + messages.triggered
    if len(triggered) != len(case.get("injections", [])):
        errors.append("Not all specified failure injections were reached.")
    model_metrics = getattr(call.interpreter, "metrics", {})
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
        "driver_errors": errors,
        "faults_triggered": triggered,
        "interpreter": call.interpreter.name,
        "interpretation_passes": call.interpretation_passes,
        "model_calls": model_metrics.get("model_calls", 0),
        "model_metrics": model_metrics,
        "elapsed_ms": round((perf_counter() - start) * 1000, 3),
        "generative_fallback_calls": 0,
        "slots": deepcopy(call.slots),
        "now": fixtures["clock"]["now"],
        "config": deepcopy(config),
    }
