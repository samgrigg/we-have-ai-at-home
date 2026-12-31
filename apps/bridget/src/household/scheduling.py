"""Deterministic, read-only scheduling over a bounded Google Calendar snapshot."""

import re
import unicodedata
from datetime import UTC, date, datetime, time, timedelta
from math import ceil
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SEARCH_HORIZON_DAYS = 90


def search_words(value):
    return set(re.findall(r"\w+", unicodedata.normalize("NFKC", value).casefold()))


class EventSearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(
        min_length=1, max_length=120, description="Event-title keywords, e.g. therapy"
    )
    start: datetime | None = Field(default=None, description="Inclusive start; omit for now.")
    end: datetime | None = Field(default=None, description="Exclusive end; omit for snapshot end.")
    limit: int = Field(default=5, ge=1, le=20)
    member: str | None = Field(
        default=None,
        max_length=100,
        description="Member key/name or me for the authenticated speaker. Omit for all calendars.",
    )

    @field_validator("query")
    @classmethod
    def nonempty_words(cls, value):
        if not search_words(value):
            raise ValueError("Provide event-title keywords")
        return value.strip()

    @model_validator(mode="after")
    def bounds(self):
        if any(value is not None and value.utcoffset() is None for value in (self.start, self.end)):
            raise ValueError("Search dates must include explicit time-zone offsets")
        if self.start is not None and self.end is not None and not self.start < self.end:
            raise ValueError("Search end must follow start")
        return self


def search_calendar_events(snapshot, query, now=None):
    now = now or datetime.now(UTC)
    if now - datetime.fromisoformat(snapshot["fetched_at"]) > timedelta(minutes=15):
        raise ValueError("Calendar snapshot is stale. Refresh your calendar at /schedule first.")
    if snapshot.get("search_version") != 1:
        raise ValueError(
            "Calendar is connected. Refresh at /schedule to enable 90-day event search."
        )
    lower = query.start or now
    upper = query.end or datetime.fromisoformat(snapshot["end"])
    if not lower < upper:
        raise ValueError("Search end must follow start")
    if lower < datetime.fromisoformat(snapshot["start"]) or upper > datetime.fromisoformat(
        snapshot["end"]
    ):
        raise ValueError(
            "Requested search range is outside the snapshot's 90-day horizon. "
            "Refresh at /schedule; do not infer that no appointment exists."
        )
    zone = ZoneInfo(snapshot["timezone"])
    words = search_words(query.query)
    matches = []
    for event in snapshot["events"]:
        if event.get("status") == "cancelled" or any(
            a.get("self") and a.get("responseStatus") == "declined"
            for a in event.get("attendees", [])
        ):
            continue
        if not words <= search_words(event.get("summary") or ""):
            continue
        event_zone = ZoneInfo(event.get("calendar_timezone") or snapshot["timezone"])
        start, end = event_time(event["start"], event_zone), event_time(event["end"], event_zone)
        if end <= start:
            raise ValueError("Invalid calendar event interval")
        if lower <= start < upper:
            all_day = "date" in event["start"]
            matches.append(
                {
                    "title": event["summary"],
                    "start": event["start"]["date"]
                    if all_day
                    else start.astimezone(zone).isoformat(),
                    "end": event["end"]["date"] if all_day else end.astimezone(zone).isoformat(),
                    "all_day": all_day,
                    "status": event.get("status", "confirmed"),
                    "calendar_name": event.get("calendar_name", "Primary calendar"),
                    "calendar_timezone": event.get("calendar_timezone", snapshot["timezone"]),
                    "_sort": start,
                }
            )
    matches.sort(key=lambda event: event["_sort"])
    for event in matches:
        del event["_sort"]
    return {
        "query": query.query,
        "events": matches[: query.limit],
        "total_count": len(matches),
        "truncated": len(matches) > query.limit,
        "searched_start": lower.astimezone(zone).isoformat(),
        "searched_end": upper.astimezone(zone).isoformat(),
        "timezone": snapshot["timezone"],
        "calendars": snapshot_calendars(snapshot),
        "fetched_at": snapshot["fetched_at"],
        "notice": "Title-keyword matches across selected calendars, ordered by start time. "
        "Only the reported window was searched; no matches does not mean none exist later. "
        "Already-started events are excluded by default. No events changed.",
    }


def snapshot_calendars(snapshot):
    return snapshot.get("calendars") or [
        {"id": "primary", "name": "Primary calendar", "timezone": snapshot.get("timezone")}
    ]


def calendar_time_context(timezone, now=None):
    """Resolve relative dates from the server clock in the calendar's IANA zone."""
    now = now or datetime.now(UTC)
    if now.utcoffset() is None:
        raise ValueError("Current time must have an explicit offset")
    zone = ZoneInfo(timezone)
    local_now = now.astimezone(zone)
    tomorrow = local_now.date() + timedelta(days=1)
    return {
        "timezone": timezone,
        "current_time": local_now.isoformat(),
        "today": local_now.date().isoformat(),
        "tomorrow": tomorrow.isoformat(),
        "tomorrow_afternoon": {
            "start": datetime.combine(tomorrow, time(12), zone).isoformat(),
            "end": datetime.combine(tomorrow, time(17), zone).isoformat(),
            "duration_minutes": 60,
            "day_start": 12,
            "day_end": 17,
        },
    }


class ScheduleQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: datetime
    end: datetime
    duration_minutes: int = Field(default=60, ge=15, le=480)
    day_start: int = Field(default=9, ge=0, le=23)
    day_end: int = Field(default=17, ge=1, le=24)
    member: str | None = Field(
        default=None,
        max_length=100,
        description="Member key/name or me, plus the family calendar. Omit for everyone.",
    )

    @model_validator(mode="after")
    def bounds(self):
        if self.start.utcoffset() is None or self.end.utcoffset() is None:
            raise ValueError("Use dates with explicit time-zone offsets")
        if not self.start < self.end <= self.start + timedelta(days=14):
            raise ValueError("Choose a window of at most 14 days")
        if self.day_start >= self.day_end:
            raise ValueError("Day end must follow day start")
        return self


class AgendaQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: date | None = Field(
        default=None, description="Local calendar date (YYYY-MM-DD); omit for today."
    )
    member: str | None = Field(
        default=None,
        max_length=100,
        description="Member key/name or me for an individual calendar. Omit for household agenda.",
    )


def read_agenda(snapshot, query, now=None):
    now = now or datetime.now(UTC)
    if now - datetime.fromisoformat(snapshot["fetched_at"]) > timedelta(minutes=15):
        raise ValueError("Calendar snapshot is stale. Refresh your calendar at /schedule first.")
    if snapshot.get("agenda_version") != 1:
        raise ValueError(
            "Calendar is connected, but needs a refresh at /schedule for agenda details."
        )
    zone = ZoneInfo(snapshot["timezone"])
    day = query.day or now.astimezone(zone).date()
    start = datetime.combine(day, time(), zone).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time(), zone).astimezone(UTC)
    if start < datetime.fromisoformat(snapshot["start"]) or end > datetime.fromisoformat(
        snapshot["end"]
    ):
        raise ValueError("Requested day is outside the calendar snapshot. Refresh at /schedule.")
    events = []
    for event in snapshot["events"]:
        if event.get("status") == "cancelled" or any(
            a.get("self") and a.get("responseStatus") == "declined"
            for a in event.get("attendees", [])
        ):
            continue
        event_zone = ZoneInfo(event.get("calendar_timezone") or snapshot["timezone"])
        event_start = event_time(event["start"], event_zone)
        event_end = event_time(event["end"], event_zone)
        if event_end <= event_start:
            raise ValueError("Invalid calendar event interval")
        if event_start < end and event_end > start:
            all_day = "date" in event["start"]
            events.append(
                {
                    "title": event.get("summary") or "Untitled event",
                    "start": event["start"]["date"]
                    if all_day
                    else event_start.astimezone(zone).isoformat(),
                    "end": event["end"]["date"]
                    if all_day
                    else event_end.astimezone(zone).isoformat(),
                    "all_day": all_day,
                    "status": event.get("status", "confirmed"),
                    "busy": event.get("transparency") != "transparent",
                    "calendar_name": event.get("calendar_name", "Primary calendar"),
                    "calendar_timezone": event.get("calendar_timezone", snapshot["timezone"]),
                    "_sort": event_start,
                }
            )
    events.sort(key=lambda event: event["_sort"])
    for event in events:
        del event["_sort"]
    return {
        "day": day.isoformat(),
        "timezone": snapshot["timezone"],
        "calendars": snapshot_calendars(snapshot),
        "fetched_at": snapshot["fetched_at"],
        "events": events[:50],
        "total_count": len(events),
        "truncated": len(events) > 50,
        "notice": "Selected calendars only. All-day dates use their source calendar's time zone "
        "and end dates are exclusive. No events changed.",
    }


def event_time(value, zone):
    if "dateTime" in value:
        result = datetime.fromisoformat(value["dateTime"].replace("Z", "+00:00"))
        if result.utcoffset() is None:
            # Unexpanded/ambiguous provider timestamps must never imply availability.
            raise ValueError("Calendar event lacks an explicit offset")
        return result.astimezone(UTC)
    return datetime.combine(date.fromisoformat(value["date"]), time(), zone).astimezone(UTC)


def busy_intervals(events, timezone):
    zone = ZoneInfo(timezone)
    result = []
    for event in events:
        if event.get("status") == "cancelled" or event.get("transparency") == "transparent":
            continue
        if any(
            a.get("self") and a.get("responseStatus") == "declined"
            for a in event.get("attendees", [])
        ):
            continue
        event_zone = (
            ZoneInfo(event["calendar_timezone"]) if event.get("calendar_timezone") else zone
        )
        start, end = event_time(event["start"], event_zone), event_time(event["end"], event_zone)
        if end <= start:
            raise ValueError("Invalid calendar event interval")
        result.append((start, end))
    return sorted(result)


def suggest_times(snapshot, query, now=None):
    now = now or datetime.now(UTC)
    if now - datetime.fromisoformat(snapshot["fetched_at"]) > timedelta(minutes=15):
        raise ValueError("Calendar snapshot is stale. Refresh your calendar first.")
    lower = max(query.start.astimezone(UTC), now.astimezone(UTC))
    upper = query.end.astimezone(UTC)
    if query.start < datetime.fromisoformat(
        snapshot["start"]
    ) or query.end > datetime.fromisoformat(snapshot["end"]):
        raise ValueError("Requested window is outside the calendar snapshot. Refresh first.")
    zone = ZoneInfo(snapshot["timezone"])
    busy = busy_intervals(snapshot["events"], snapshot["timezone"])
    duration = timedelta(minutes=query.duration_minutes)
    day = lower.astimezone(zone).date()
    slots = []
    while day <= upper.astimezone(zone).date() and len(slots) < 10:
        opening = datetime.combine(day, time(query.day_start), zone).astimezone(UTC)
        closing = datetime.combine(day, time(), zone) + timedelta(hours=query.day_end)
        closing = min(closing.astimezone(UTC), upper)
        cursor = max(opening, lower)
        # Round forward to a quarter-hour in absolute time, including DST transitions.
        cursor = datetime.fromtimestamp(ceil(cursor.timestamp() / 900) * 900, UTC)
        while cursor + duration <= closing and len(slots) < 10:
            conflict = next(((a, b) for a, b in busy if a < cursor + duration and b > cursor), None)
            if conflict:
                cursor = conflict[1]
                cursor = datetime.fromtimestamp(ceil(cursor.timestamp() / 900) * 900, UTC)
                continue
            slots.append(
                {
                    "start": cursor.astimezone(zone).isoformat(),
                    "end": (cursor + duration).astimezone(zone).isoformat(),
                }
            )
            cursor += duration
        day += timedelta(days=1)
    return {
        "suggestions": slots,
        "timezone": snapshot["timezone"],
        "fetched_at": snapshot["fetched_at"],
        "calendars": snapshot_calendars(snapshot),
        "notice": "Suggestions check every selected calendar: "
        + ", ".join(c["name"] for c in snapshot_calendars(snapshot))
        + ". No time has been reserved.",
    }
