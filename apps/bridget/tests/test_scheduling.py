from datetime import UTC, datetime, timedelta

import pytest
from household.scheduling import ScheduleQuery, busy_intervals, suggest_times
from pydantic import ValidationError

NOW = datetime(2026, 12, 30, 15, tzinfo=UTC)


def snapshot(events=(), timezone="America/Denver", now=NOW):
    return {
        "start": now.isoformat(),
        "end": (now + timedelta(days=14)).isoformat(),
        "fetched_at": now.isoformat(),
        "timezone": timezone,
        "events": list(events),
    }


def query(**kwargs):
    return ScheduleQuery(start=NOW, end=NOW + timedelta(days=1), **kwargs)


def event(start, end, **kwargs):
    return {"start": {"dateTime": start}, "end": {"dateTime": end}, **kwargs}


def test_conflicts_overlap_adjacency_and_duration():
    events = [
        event("2026-12-30T09:00:00-07:00", "2026-12-30T10:00:00-07:00"),
        event("2026-12-30T09:45:00-07:00", "2026-12-30T10:30:00-07:00"),
    ]
    result = suggest_times(snapshot(events), query(), now=NOW)
    assert result["suggestions"][0] == {
        "start": "2026-12-30T10:30:00-07:00",
        "end": "2026-12-30T11:30:00-07:00",
    }
    for slot in result["suggestions"]:
        a, b = datetime.fromisoformat(slot["start"]), datetime.fromisoformat(slot["end"])
        assert b - a == timedelta(hours=1)
        assert all(not (x < b and y > a) for x, y in busy_intervals(events, "America/Denver"))


def test_all_day_exclusive_end_and_nonblocking_events():
    events = [
        {"start": {"date": "2026-12-30"}, "end": {"date": "2026-12-31"}},
        {"status": "cancelled"},
        {"transparency": "transparent"},
        {"attendees": [{"self": True, "responseStatus": "declined"}]},
    ]
    result = suggest_times(snapshot(events), query(), now=NOW)
    assert not result["suggestions"]
    assert len(busy_intervals(events, "America/Denver")) == 1


def test_stale_and_uncovered_windows_are_rejected():
    with pytest.raises(ValueError, match="stale"):
        suggest_times(snapshot(), query(), now=NOW + timedelta(minutes=16))
    data = snapshot()
    data["end"] = (NOW + timedelta(hours=2)).isoformat()
    with pytest.raises(ValueError, match="outside"):
        suggest_times(data, query(), now=NOW)


def test_fractional_second_rounds_forward_and_never_suggests_past():
    now = NOW.replace(hour=16, microsecond=500000)
    data = snapshot()
    data["fetched_at"] = now.isoformat()
    result = suggest_times(data, query(), now=now)
    assert result["suggestions"][0]["start"] == "2026-12-30T09:15:00-07:00"


def test_dst_all_day_is_23_hours_in_spring():
    intervals = busy_intervals(
        [{"start": {"date": "2026-03-08"}, "end": {"date": "2026-03-09"}}], "America/Denver"
    )
    assert intervals[0][1] - intervals[0][0] == timedelta(hours=23)


def test_invalid_bounds_and_ambiguous_provider_timestamp():
    with pytest.raises(ValidationError):
        ScheduleQuery(start="2026-12-30T09:00:00", end="2026-12-30T17:00:00")
    with pytest.raises(ValidationError):
        query(day_start=17, day_end=9)
    with pytest.raises(ValueError, match="offset"):
        busy_intervals([event("2026-12-30T09:00:00", "2026-12-30T10:00:00")], "UTC")


@pytest.mark.parametrize(
    "now, timezone, today, tomorrow, start",
    [
        # The server's UTC date must not replace the member's local date.
        (
            "2026-12-31T02:00:00+00:00",
            "America/Denver",
            "2026-12-30",
            "2026-12-31",
            "2026-12-31T12:00:00-07:00",
        ),
        (
            "2026-12-31T23:00:00+00:00",
            "Asia/Tokyo",
            "2027-01-01",
            "2027-01-02",
            "2027-01-02T12:00:00+09:00",
        ),
        # Tomorrow's offset can differ from today's, at either DST boundary.
        (
            "2026-03-07T19:00:00+00:00",
            "America/Denver",
            "2026-03-07",
            "2026-03-08",
            "2026-03-08T12:00:00-06:00",
        ),
        (
            "2026-10-31T18:00:00+00:00",
            "America/Denver",
            "2026-10-31",
            "2026-11-01",
            "2026-11-01T12:00:00-07:00",
        ),
    ],
)
def test_relative_calendar_dates_use_local_day_and_target_date_offset(
    now, timezone, today, tomorrow, start
):
    from household.scheduling import calendar_time_context

    context = calendar_time_context(timezone, datetime.fromisoformat(now))
    assert context["today"] == today
    assert context["tomorrow"] == tomorrow
    assert context["timezone"] == timezone
    window = ScheduleQuery.model_validate(context["tomorrow_afternoon"])
    assert window.start.isoformat() == start
    assert window.end.hour == 17
    assert window.end - window.start == timedelta(hours=5)
    assert window.duration_minutes == 60
    assert window.day_start == 12 and window.day_end == 17


def test_relative_calendar_dates_roll_over_at_local_midnight():
    from household.scheduling import calendar_time_context

    before = calendar_time_context("America/Denver", datetime(2026, 12, 31, 6, 59, tzinfo=UTC))
    after = calendar_time_context("America/Denver", datetime(2026, 12, 31, 7, 0, tzinfo=UTC))
    assert before["tomorrow"] == "2026-12-31"
    assert after["tomorrow"] == "2027-01-01"
