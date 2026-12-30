"""One-pass, conservative rule interpreter: a baseline, not a learned language model."""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta


class InterpretationError(Exception):
    """Interpretation failed validation or inference; no action is authorized."""


@dataclass
class Interpretation:
    intent: str | None = None
    fields: dict = field(default_factory=dict)
    lookup: dict = field(default_factory=dict)
    affirmative: bool = False
    negative: bool = False
    handoff: str | None = None
    message: str | None = None
    faq_topics: list[str] = field(default_factory=list)


def _has(text, phrase):
    return re.search(r"\b" + re.escape(phrase.lower()) + r"\b", text) is not None


def _date(text, now):
    months = {datetime(2000, month, 1).strftime("%B").lower(): month for month in range(1, 13)}
    match = re.search(
        r"\b(" + "|".join(months) + r")\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(20\d{2}))?\b", text
    )
    if match:
        try:
            return date(int(match[3] or now.year), months[match[1]], int(match[2])).isoformat()
        except ValueError:
            return None
    if _has(text, "tomorrow"):
        return (now.date() + timedelta(days=1)).isoformat()
    if _has(text, "today"):
        return now.date().isoformat()
    return None


def _time(text):
    match = re.search(r"\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)", text)
    if match and 1 <= int(match[1]) <= 12 and int(match[2] or 0) <= 59:
        hour = int(match[1]) % 12 + (12 if match[3].startswith("p") else 0)
        return f"{hour:02d}:{int(match[2] or 0):02d}"
    return None


class RuleInterpreter:
    name = "deterministic_rules_v1"

    def __init__(self, config):
        self.config = config

    def interpret(self, text, *, task=None, pending=None, now):
        lower = text.lower().replace("’", "'")
        result = Interpretation()
        if re.search(r"\b(hours|open|close|closed)\b", lower):
            result.faq_topics.append("hours")
        if re.search(r"\b(address|located|location)\b|\bwhere\b.*\b(drop|shop|you)\b", lower):
            result.faq_topics.append("location")
        if re.search(r"\b(cost|price|include)\b|\bhow much\b", lower):
            result.faq_topics.append("service")
        result.affirmative = bool(re.search(r"\b(yes|correct|confirm|go ahead)\b", lower))
        result.negative = bool(
            re.search(
                r"\b(no|don't|do not|never mind|skip it|goodbye|leave it|call back|"
                r"try another day)\b",
                lower,
            )
        )
        if re.search(
            r"\b(ask|have)\b.*\b(owner|staff)\b.*\bcall\b|\bleave (?:a )?message\b", lower
        ):
            result.intent, result.message = "message", text
        elif re.search(r"\bcancel\b", lower):
            result.intent = "cancel"
        elif re.search(r"\b(move|reschedule|change)\b", lower):
            result.intent = "reschedule"
        elif result.faq_topics:
            result.intent = "faq"
        elif re.search(r"\b(book|get|want|exterior|interior|full detail|wash)\b", lower):
            result.intent = "book"

        if pending == "confirm_phone" and re.fullmatch(
            r"(?:please )?change(?: it| (?:the |my )?(?:callback |phone )?number)?(?: please)?"
            r"|(?:that's|that is|it's|it is) (?:wrong|not correct|incorrect)",
            lower.strip(" .!?"),
        ):
            # Reject only this number readback, without changing the appointment task.
            result.intent = None
            result.negative, result.affirmative = True, False

        if re.search(r"\b(both|two vehicles|two cars|recurring|every week)\b", lower):
            result.handoff = (
                "multiple_vehicles_or_operations"
                if "both" in lower or "two" in lower
                else "recurring_booking"
            )
        for vehicle in self.config["eligibility"]["unsupported_vehicles"]:
            if _has(lower, vehicle.replace("_", " ")):
                result.handoff = "unsupported_vehicle"
        special_words = [
            condition.replace("_", " ")
            for condition in self.config["eligibility"]["staff_review_conditions"]
        ]
        special_words += ["mold", "bodily waste", "severe stains", "strong odor"]
        for phrase in special_words:
            if _has(lower, phrase) and not re.search(
                r"\b(no|without)\s+" + re.escape(phrase), lower
            ):
                result.handoff = "special_condition"
        if (
            re.search(r"\b(guarantee|guaranteed|discount|complaint|refund)\b", lower)
            and not result.handoff
        ):
            result.handoff = "custom_work"

        name_match = re.search(
            r"(?:I'm\s+|I am\s+|call\s+|name is\s+)([A-Z][a-z]+\s+[A-Z][a-z]+)", text
        )
        if name_match:
            result.fields["name"] = name_match[1]
        elif pending == "ask_name" and re.fullmatch(r"[A-Za-z][A-Za-z '-]{1,79}", text.strip()):
            result.fields["name"] = text.strip()
        phone = re.search(
            r"(?<!\d)(?:\+?1[- .]?)?\(?([2-9]\d{2})\)?[- .]?(\d{3})[- .]?(\d{4})(?!\d)", text
        )
        if phone:
            result.fields["callback_phone"] = "+1" + "".join(phone.groups())

        effective_task = task or result.intent
        before, separator, after = (
            lower.partition(" to ") if effective_task == "reschedule" else (lower, "", "")
        )
        target = after if separator else lower
        service_matches = [s["id"] for s in self.config["services"] if _has(target, s["name"])]
        if len(service_matches) == 1:
            result.fields["service_id"] = service_matches[0]
        elif len(service_matches) > 1:
            result.handoff = "custom_work"
        selecting_target = effective_task == "reschedule" and pending in {
            "ask_start",
            "confirm_reschedule",
            "unavailable",
        }
        if effective_task in {"reschedule", "cancel"} and not selecting_target:
            old_date = _date(before, now)
            if old_date:
                result.lookup["date"] = old_date
            for service in self.config["services"]:
                if _has(before, service["name"]):
                    result.lookup["service_id"] = service["id"]
            reference = re.search(r"\bb\d{3}\b", lower)
            if reference:
                result.lookup["id"] = reference[0].upper()
        if effective_task not in {"cancel", "message"} and (
            effective_task != "reschedule" or separator or selecting_target
        ):
            day = _date(target, now)
            clock = _time(target)
            if day:
                result.fields["date"] = day
            if clock:
                result.fields["time"] = clock

        matched_categories = {
            category
            for category, aliases in self.config["vehicle_categories"].items()
            if any(_has(lower, alias) for alias in aliases)
        }
        if len(matched_categories) == 1:
            result.fields["vehicle_category"] = matched_categories.pop()
        elif len(matched_categories) > 1:
            result.handoff = "multiple_vehicles_or_operations"
        if re.search(r"\b(routine|ordinary|road dirt|just dirt)\b", lower):
            result.fields["condition"] = self.config["eligibility"]["allowed_condition"]
        if result.intent == "message" or pending in {"ask_message", "confirm_message"}:
            result.message = text if pending != "confirm_message" else None
        return result
