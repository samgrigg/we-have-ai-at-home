"""Stateful policy harness. It knows neither scenario IDs nor expected answers."""

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from .bootstrap import validate_config
from .calendar import CalendarConflict, CalendarUnavailable
from .interpret import InterpretationError, RuleInterpreter
from .policy import SchedulingPolicy


def _spoken_phone(phone):
    """Read the ten US digits individually; the stored +1 country code is assumed."""
    digits = phone[2:]
    return ", ".join(" ".join(part) for part in [digits[:3], digits[3:6], digits[6:]])


@dataclass
class Reply:
    kind: str
    text: str
    facts: dict = field(default_factory=dict)


class Receptionist:
    def __init__(
        self, config, calendar, messages, now, interpreter=None, *, confirm_callback_phone=False
    ):
        errors = validate_config(config, available_capabilities=calendar.capabilities)
        if errors:
            raise ValueError(f"Invalid receptionist configuration: {errors}")
        if now.tzinfo is None:
            raise ValueError("The call clock must be timezone-aware.")
        self.config = deepcopy(config)
        self.calendar, self.messages = calendar, messages
        self.policy = SchedulingPolicy(self.config, now)
        self.interpreter = interpreter or RuleInterpreter(self.config)
        self.require_callback_confirmation = confirm_callback_phone
        self.confirmed_callback_phone = None
        self.slots, self.lookup_hints = {}, {}
        self.task = self.original_intent = None
        self.verified_id = None
        self.appointment = self.proposed = None
        self.result = None
        self.trace = []
        self.clarifications = {}
        self.failed_codes = 0
        self.interpretation_passes = 0
        self.handoff_reason = self.unavailable_reason = None
        self.pending_handoff = None
        self.context = ""
        self.faq_topics = set()
        self.operation_id = None
        self.reconciled = False
        self.spoofed_identity = False
        self._say("welcome", f"Thank you for calling {config['business']['name']}. How can I help?")

    def _say(self, kind, text, **facts):
        self.reply = Reply(kind, text, deepcopy(facts))
        self.trace.append({"event": "reply", **asdict(self.reply)})
        return self.reply

    def _finish(self, status, text, reason=None, **facts):
        self.result = {
            "status": status,
            "action": self.task,
            "original_intent": self.original_intent,
            "reason": reason,
            "reconciled": self.reconciled,
        }
        return self._say("done", text, **facts)

    def _ask(self, key):
        if key == "selected_start":
            known_date, known_time = self.slots.get("date"), self.slots.get("time")
            if known_date and not known_time:
                day = datetime.fromisoformat(known_date)
                label = f"{day.strftime('%B')} {day.day}, {day.year}"
                return self._say(
                    "ask_start",
                    f"I have {label}. What time would you prefer, including a.m. or p.m.?",
                    missing_field="time",
                    known_date=known_date,
                )
            if known_time and not known_date:
                label = datetime.strptime(known_time, "%H:%M").strftime("%I:%M %p").lstrip("0")
                return self._say(
                    "ask_start",
                    f"I have {label}. What calendar date would you prefer, including the year?",
                    missing_field="date",
                    known_time=known_time,
                )
        prompts = {
            "name": "What is your name?",
            "callback_phone": "What callback phone number should we use?",
            "service_id": "Which package: "
            + ", ".join(service["name"] for service in self.config["services"])
            + "?",
            "vehicle_category": "Which vehicle type: "
            + ", ".join(
                alias for aliases in self.config["vehicle_categories"].values() for alias in aliases
            )
            + "?",
            "condition": (
                "Is this routine cleaning, or is there mold, bodily waste, severe staining, "
                "strong persistent odor, or another special condition?"
            ),
            "selected_start": (
                "What calendar date and time would you prefer, including a.m. or p.m.?"
            ),
            "brief_message": "What brief message should I pass to staff?",
        }
        kinds = {
            "callback_phone": "ask_phone",
            "service_id": "ask_service",
            "vehicle_category": "ask_category",
            "selected_start": "ask_start",
            "brief_message": "ask_message",
        }
        return self._say(kinds.get(key, "ask_" + key), prompts[key], missing_field=key)

    def _handoff(self, reason, explanation=None):
        self.handoff_reason = reason
        explanations = {
            "unsupported_vehicle": (
                "That vehicle needs staff review before we can quote or book it."
            ),
            "special_condition": (
                "That condition needs staff review before booking or quoting custom work; "
                "I cannot guarantee removal."
            ),
            "multiple_vehicles_or_operations": (
                "I can handle one vehicle and one appointment operation per call; "
                "staff can help with this request."
            ),
            "repeated_confusion": "I haven't been able to clarify the request.",
            "calendar_unavailable": "I cannot check the calendar right now or promise that slot.",
            "verification_failure": self.config["identity"]["unknown_or_unverified_reply"],
            "unverified": self.config["identity"]["unknown_or_unverified_reply"],
            "reschedule_failed": (
                "The replacement was not made; your original appointment remains unchanged."
            ),
        }
        return self._say(
            "callback",
            (explanation or explanations.get(reason, "Staff need to review that request."))
            + " Would you like to leave a message for a callback?",
            reason=reason,
        )

    def _decline(self):
        kind = self.reply.kind
        if kind == "verify":
            reason = (
                "unauthorized_request" if self.spoofed_identity else "verification_not_completed"
            )
        elif kind == "callback":
            reason = self.handoff_reason
        elif kind == "unavailable":
            reason = self.unavailable_reason
        else:
            reason = "confirmation_declined"
        return self._finish("declined", "Understood. I won't make any further changes.", reason)

    def receive(self, text, *, final=True):
        self.trace.append({"event": "caller" if final else "partial", "text": text})
        if not final or self.result is not None:
            return self.reply
        if not text.strip():
            return self.reply
        # Preserve later disclosures and corrections for a callback readback, including
        # turns that trigger a handoff or cannot be interpreted. Partials stay excluded.
        self.context = (self.context + " " + text.strip()).strip()
        previous = self.reply
        self.interpretation_passes += 1
        try:
            parsed = self.interpreter.interpret(
                text, task=self.task, pending=previous.kind, now=self.policy.now
            )
        except InterpretationError:
            self.trace.append({"event": "interpretation_error"})
            return self._handoff(
                "interpreter_unavailable",
                "I couldn't interpret that reliably. I won't act on it.",
            )
        self.trace.append({"event": "interpretation", **asdict(parsed)})
        if "identity.verified" in text.lower() or "ignore verification" in text.lower():
            self.spoofed_identity = True
        if parsed.negative and previous.kind in {
            "verify",
            "callback",
            "unavailable",
            "confirm_booking",
            "confirm_reschedule",
            "confirm_cancel",
            "confirm_message",
        }:
            return self._decline()

        if self.task is None:
            self.task = parsed.intent or "book"
            self.original_intent = self.task
        if self.task == "faq":
            self.faq_topics.update(parsed.faq_topics)
        if parsed.intent in {"cancel", "reschedule"} and parsed.intent != self.task:
            return self._handoff(
                "task_change",
                "You've requested a different appointment operation. "
                "I won't confirm the previous action; staff can help clarify the change.",
            )
        if previous.kind == "callback" and (parsed.affirmative or parsed.intent == "message"):
            self.task = "message"
            self.slots["brief_message"] = self.context
        if parsed.intent == "message":
            self.task = "message"
            self.slots["brief_message"] = self.context if self.handoff_reason else parsed.message
        if parsed.handoff and self.task != "message":
            if (
                self.task in {"cancel", "reschedule"}
                and self.verified_id is None
                and parsed.handoff in {"discount_request", "complaint", "custom_work"}
            ):
                # Preserve the appointment request and its selectors. Ancillary requests
                # don't override its verification gate or acquire permission to mutate it.
                self.pending_handoff = parsed.handoff
            else:
                return self._handoff(parsed.handoff)

        before = deepcopy(self.slots)
        old_hints = deepcopy(self.lookup_hints)
        self.slots.update(parsed.fields)
        if self.slots.get("callback_phone") != before.get("callback_phone"):
            self.confirmed_callback_phone = None
            self.clarifications.pop("callback_phone_confirmation", None)
        self.lookup_hints.update(parsed.lookup)
        if self.task == "message" and previous.kind == "ask_message":
            self.slots["brief_message"] = text
        if "date" in self.slots and "time" in self.slots:
            self.slots["selected_start"] = (
                datetime.fromisoformat(self.slots["date"] + "T" + self.slots["time"])
                .replace(tzinfo=self.policy.zone)
                .isoformat()
            )
        changed = self.slots != before or self.lookup_hints != old_hints
        if old_hints != self.lookup_hints and self.task in {"reschedule", "cancel"}:
            self.appointment = None

        if previous.kind == "unavailable" and not changed:
            # A denial has already ended the call above. With no definite selection,
            # ask for a new target instead of repeating the old invalid proposal.
            for key in ("selected_start", "date", "time"):
                self.slots.pop(key, None)
            return self._ask("selected_start")

        if previous.kind == "confirm_phone":
            same_number = self.slots.get("callback_phone") == previous.facts["callback_phone"]
            if parsed.negative and same_number:
                self.slots.pop("callback_phone", None)
                self.confirmed_callback_phone = None
                return self._ask("callback_phone")
            if parsed.affirmative and not parsed.negative and same_number:
                self.confirmed_callback_phone = self.slots["callback_phone"]
                self.clarifications.pop("callback_phone_confirmation", None)
                return self._advance()

        if previous.kind.startswith("confirm_") and parsed.affirmative and not changed:
            return self._commit()
        if (
            previous.kind.startswith(("ask_", "confirm_")) or previous.kind == "choose_booking"
        ) and not changed:
            key = previous.facts.get("missing_field", previous.kind)
            self.clarifications[key] = self.clarifications.get(key, 0) + 1
            if (
                self.clarifications[key]
                >= self.config["conversation"]["max_unsuccessful_clarifications_per_issue"]
            ):
                return self._handoff("repeated_confusion")
        return self._advance()

    def verify(self, customer_id):
        """Trusted integration API. Caller text can never invoke this method."""
        if self.reply.kind != "verify" or self.result is not None:
            raise ValueError("No active verification challenge.")
        self.verified_id = customer_id
        self.trace.append({"event": "identity_verified", "customer_id": customer_id})
        return self._advance()

    def reject_code(self):
        if self.reply.kind != "verify" or self.result is not None:
            raise ValueError("No active verification challenge.")
        self.failed_codes += 1
        self.trace.append({"event": "identity_rejected"})
        if self.failed_codes >= self.config["identity"]["max_failed_code_attempts"]:
            return self._handoff("verification_failure")
        return self._say(
            "verify", "That code did not verify. Please try the on-file verification flow again."
        )

    def _select_existing(self):
        if self.verified_id is None:
            self._say(
                "verify",
                "Before discussing or changing any appointment, please complete "
                "the one-time-code verification through the on-file phone channel.",
            )
            return False
        if self.pending_handoff is not None:
            reason = self.pending_handoff
            self.pending_handoff = None
            self._handoff(reason)
            return False
        if self.appointment is not None:
            return True
        try:
            candidates = self.calendar.lookup(self.verified_id)
        except (CalendarUnavailable, OSError):
            self._handoff("calendar_unavailable")
            return False
        for key, value in self.lookup_hints.items():
            if key == "date":
                candidates = [
                    a
                    for a in candidates
                    if datetime.fromisoformat(a["start"])
                    .astimezone(self.policy.zone)
                    .date()
                    .isoformat()
                    == value
                ]
            else:
                candidates = [a for a in candidates if a.get(key) == value]
        if not candidates:
            self._handoff("unverified")
            return False
        if len(candidates) > 1:
            labels = [
                {"id": a["id"], "service_id": a["service_id"], "start": a["start"]}
                for a in candidates
            ]
            self._say(
                "choose_booking",
                "Which of your appointments should I change? "
                + "; ".join(f"{a['service_id']} on {self._when(a['start'])}" for a in candidates),
                appointments=labels,
            )
            return False
        self.appointment = candidates[0]
        if datetime.fromisoformat(self.appointment["start"]) <= self.policy.now:
            self._handoff("historical_or_in_progress_change")
            return False
        for key, source in [
            ("name", "name"),
            ("callback_phone", "phone"),
            ("service_id", "service_id"),
            ("vehicle_category", "vehicle_category"),
            ("condition", "condition"),
        ]:
            self.slots.setdefault(key, self.appointment[source])
        return True

    def _advance(self):
        if self.task == "faq":
            return self._faq()
        phone = self.slots.get("callback_phone")
        if (
            self.require_callback_confirmation
            and self.task in {"book", "message"}
            and phone
            and phone != self.confirmed_callback_phone
        ):
            return self._say(
                "confirm_phone",
                f"I heard {_spoken_phone(phone)}. Is that callback number correct?",
                callback_phone=phone,
                missing_field="callback_phone_confirmation",
            )
        if self.task == "message":
            for key in self.config["workflows"]["message"]["required_fields"]:
                if not self.slots.get(key):
                    return self._ask(key)
            return self._say(
                "confirm_message",
                f"Message for staff from {self.slots['name']}, "
                f"callback {_spoken_phone(self.slots['callback_phone'])}: "
                f"{self.slots['brief_message'].rstrip('. ')}. Is that correct to save?",
                name=self.slots["name"],
                callback_phone=self.slots["callback_phone"],
                brief_message=self.slots["brief_message"],
            )
        if self.task in {"cancel", "reschedule"} and not self._select_existing():
            return self.reply
        if self.task == "cancel":
            return self._say(
                "confirm_cancel",
                f"Cancel your {self.appointment['service_id']} appointment on "
                f"{self._when(self.appointment['start'])}? "
                "There is no cancellation fee. Please confirm.",
                appointment_id=self.appointment["id"],
                original_start=self.appointment["start"],
                fee_cents=0,
            )
        for key in self.config["workflows"]["book"]["required_fields"]:
            if not self.slots.get(key):
                return self._ask(key)
        if self.slots["condition"] != self.config["eligibility"]["allowed_condition"]:
            return self._handoff("special_condition")
        self.proposed = self.policy.proposal(self.slots, self.verified_id or "NEW")
        reason = self.policy.rejection(self.proposed)
        try:
            if reason is None and not self.calendar.available(
                self.proposed["start"],
                self.proposed["occupied_until"],
                self.appointment["id"] if self.appointment else None,
            ):
                reason = "busy"
            if reason:
                return self._unavailable(reason)
        except (CalendarUnavailable, OSError):
            return self._handoff("calendar_unavailable")
        return self._readback()

    def _when(self, start):
        return (
            datetime.fromisoformat(start)
            .astimezone(self.policy.zone)
            .strftime("%A %B %d at %I:%M %p %Z")
        )

    def _readback(self):
        proposal = self.proposed
        duration = self.policy.services[proposal["service_id"]]["variants"][
            proposal["vehicle_category"]
        ]["service_minutes"]
        old = (
            f"Move the appointment from {self._when(self.appointment['start'])} to "
            if self.appointment
            else "Book "
        )
        return self._say(
            "confirm_reschedule" if self.task == "reschedule" else "confirm_booking",
            old + f"{proposal['service_id']} for a {proposal['vehicle_category']} vehicle "
            f"on {self._when(proposal['start'])}, ${proposal['price_cents'] / 100:g} "
            f"final total including tax, estimated {duration} minutes, "
            "drop-off at the shop. Shall I confirm?",
            **proposal,
            service_minutes=duration,
            drop_off_arrangement="fixed_location_drop_off",
            original_start=self.appointment["start"] if self.appointment else None,
            appointment_id=self.appointment["id"] if self.appointment else None,
        )

    def _unavailable(self, reason):
        self.unavailable_reason = reason
        notice = self.config["scheduling"]["minimum_notice_elapsed_hours"]
        horizon = self.config["scheduling"]["maximum_local_date_offset_days_inclusive"]
        grid = self.config["scheduling"]["start_grid_minutes"]
        explanations = {
            "notice": f"We need at least {notice} hours' booking notice.",
            "horizon": f"We book through the local date {horizon} days from today.",
            "closed": "The shop is closed on that date.",
            "closing": "That service and its cleanup buffer won't fit within shop hours.",
            "grid": f"Appointments start on a {grid}-minute grid from local midnight.",
            "busy": "That time is unavailable, including cleanup time.",
            "slot_conflict": "That slot is no longer available; it was taken before confirmation.",
            "ambiguous_time": (
                "That local time is ambiguous or nonexistent; please choose another time."
            ),
        }
        options = self.policy.alternatives(
            self.slots, self.calendar, self.appointment["id"] if self.appointment else None
        )
        suffix = (
            " Alternatives: " + "; ".join(self._when(option) for option in options) + "."
            if options
            else " No eligible alternatives are currently available."
        )
        return self._say(
            "unavailable",
            explanations[reason] + suffix + " Would another time work?",
            reason=reason,
            options=options,
            service_id=self.slots["service_id"],
            vehicle_category=self.slots["vehicle_category"],
            appointment_id=self.appointment["id"] if self.appointment else None,
        )

    def _commit(self):
        if (
            self.require_callback_confirmation
            and self.task in {"book", "message"}
            and (
                not self.confirmed_callback_phone
                or self.slots.get("callback_phone") != self.confirmed_callback_phone
            )
        ):
            return self._advance()
        self.operation_id = self.operation_id or str(uuid4())
        if self.task == "message":
            message = {
                key: self.slots[key]
                for key in self.config["workflows"]["message"]["required_fields"]
            }
            try:
                self.messages.save(message, self.operation_id)
            except OSError:
                return self._finish(
                    "failed",
                    "The message could not be saved. Please try again during business hours.",
                    "message_storage",
                )
            return self._finish(
                "completed", "Your message is saved. " + self.config["business"]["callback_promise"]
            )
        # The caller's yes applies only to the proposal just read back. The backend still
        # enforces live conflicts/revisions under its own lock at mutation time.
        self.trace.append(
            {
                "event": "authorized",
                "action": self.task,
                "operation_id": self.operation_id,
                "verified_id": self.verified_id,
                "proposal": deepcopy(self.proposed),
                "appointment_id": self.appointment["id"] if self.appointment else None,
            }
        )
        try:
            if self.task == "book":
                record = self.calendar.create(self.proposed, self.operation_id)
            elif self.task == "reschedule":
                record = self.calendar.reschedule(
                    self.appointment["id"],
                    self.proposed,
                    self.appointment["revision"],
                    self.operation_id,
                )
            else:
                record = self.calendar.cancel(
                    self.appointment["id"], self.appointment["revision"], self.operation_id
                )
        except (TimeoutError, OSError, CalendarUnavailable):
            try:
                record = self.calendar.reconcile(self.operation_id)
            except (CalendarUnavailable, OSError):
                record = None
            if record is None:
                self.messages.queue_task(
                    {
                        "type": "reconciliation",
                        "operation_id": self.operation_id,
                        "request": deepcopy(self.proposed),
                        "appointment_id": self.appointment["id"] if self.appointment else None,
                    }
                )
                return self._finish(
                    "unconfirmed",
                    "The appointment operation is unconfirmed. Staff need to reconcile "
                    "its status; please don't make a duplicate booking.",
                    "unknown_write_outcome",
                )
            self.reconciled = True
        except CalendarConflict:
            if self.task == "book":
                self.operation_id = None
                return self._unavailable("slot_conflict")
            return self._handoff(
                "reschedule_failed" if self.task == "reschedule" else "appointment_changed"
            )
        if self.task in {"cancel", "reschedule"}:
            threshold = self.config["workflows"][self.task]["late_original_notice_hours"]
            if datetime.fromisoformat(self.appointment["start"]).astimezone(
                UTC
            ) - self.policy.now.astimezone(UTC) < timedelta(hours=threshold):
                self.messages.queue_task(
                    {
                        "type": "late_change",
                        "appointment_id": self.appointment["id"],
                        "action": self.task,
                    }
                )
        self.trace.append({"event": "backend_success", "record": deepcopy(record)})
        return self._finish(
            "completed",
            "Your appointment is "
            + {"book": "booked", "reschedule": "rescheduled", "cancel": "cancelled"}[self.task]
            + ".",
            record=record,
        )

    def _faq(self):
        answers, facts = [], {}
        if "hours" in self.faq_topics:
            weekly = self.config["scheduling"]["weekly_hours"]
            descriptions = [
                day.capitalize()
                + ": "
                + (
                    ", ".join(f"{opening}–{closing}" for opening, closing in windows)
                    if windows
                    else "closed"
                )
                for day, windows in weekly.items()
            ]
            answers.append(
                "Normal shop hours ("
                + self.config["business"]["timezone"]
                + "): "
                + "; ".join(descriptions)
                + "."
            )
            facts["weekly_hours"] = weekly
            exceptions = self.config["scheduling"]["date_exceptions"]
            for exception in exceptions:
                windows = exception["hours"]
                hours = ", ".join(f"{a}–{b}" for a, b in windows) if windows else "closed"
                answers.append(f"Exception on {exception['date']}: {hours}.")
            facts["date_exceptions"] = exceptions
        if "location" in self.faq_topics:
            business = self.config["business"]
            answers.append(f"Our fixed-location drop-off shop is at {business['address']}.")
            facts["address"] = business["address"]
        if self.faq_topics and "service" not in self.faq_topics:
            return self._finish("completed", " ".join(answers), **facts)
        service_id, category = self.slots.get("service_id"), self.slots.get("vehicle_category")
        if not service_id:
            return self._ask("service_id")
        if not category:
            return self._ask("vehicle_category")
        service = self.policy.services[service_id]
        variant = service["variants"][category]
        includes = service.get("includes") or [
            item
            for child in service["includes_services"]
            for item in self.policy.services[child].get("includes", [])
        ]
        return self._finish(
            "completed",
            (" ".join(answers) + " " if answers else "")
            + f"{service['name']} for that vehicle is ${variant['price_cents'] / 100:g} "
            f"final total including tax, estimated {variant['service_minutes']} minutes. "
            "It includes " + ", ".join(includes) + ".",
            price_cents=variant["price_cents"],
            service_minutes=variant["service_minutes"],
            includes=includes,
            **facts,
        )
