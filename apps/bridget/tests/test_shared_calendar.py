import asyncio
from datetime import UTC, datetime
from urllib.parse import quote

import pytest
from household.calendar import CalendarSelection, fetch_selected_snapshot
from household.scheduling import AgendaQuery, ScheduleQuery, read_agenda, suggest_times
from pydantic import ValidationError

NOW = datetime(2026, 12, 30, 15, tzinfo=UTC)
FAMILY_ID = "family@group.calendar.google.com"


class Response:
    def __init__(self, page, fail=False):
        self.page, self.fail = page, fail

    def raise_for_status(self):
        if self.fail:
            raise ValueError("Provider denied access")

    def json(self):
        return self.page


class Google:
    def __init__(self, fail_family=False, all_day=False):
        self.calls, self.fail_family, self.all_day = [], fail_family, all_day

    async def get(self, url, **kwargs):
        self.calls.append(url)
        if "/primary/" in url:
            return Response(
                {
                    "summary": "Personal",
                    "timeZone": "America/Denver",
                    "items": [
                        {
                            "summary": "Personal appointment",
                            "start": {"dateTime": "2026-12-30T09:00:00-07:00"},
                            "end": {"dateTime": "2026-12-30T10:00:00-07:00"},
                        }
                    ],
                }
            )
        assert quote(FAMILY_ID, safe="") in url
        event = {
            "summary": "Family appointment",
            "start": {"dateTime": "2026-12-30T16:30:00Z"},
            "end": {"dateTime": "2026-12-30T18:00:00Z"},
        }
        if self.all_day:
            event = {
                "summary": "Family day",
                "start": {"date": "2026-12-31"},
                "end": {"date": "2027-01-01"},
            }
        return Response(
            {"summary": "Family", "timeZone": "UTC", "items": [event]}, self.fail_family
        )


def test_agenda_labels_both_sources_and_availability_excludes_both_calendars():
    google = Google()
    snapshot = asyncio.run(fetch_selected_snapshot(google, {}, FAMILY_ID, now=NOW))
    assert snapshot["timezone"] == "America/Denver"
    assert snapshot["family_calendar_id"] == FAMILY_ID
    assert [c["name"] for c in snapshot["calendars"]] == ["Personal", "Family"]
    agenda = read_agenda(snapshot, AgendaQuery(), now=NOW)
    assert [e["calendar_name"] for e in agenda["events"]] == ["Personal", "Family"]
    assert agenda["events"][1]["start"] == "2026-12-30T09:30:00-07:00"
    result = suggest_times(
        snapshot,
        ScheduleQuery(start="2026-12-30T09:00:00-07:00", end="2026-12-30T17:00:00-07:00"),
        now=NOW,
    )
    assert result["suggestions"][0]["start"] == "2026-12-30T11:00:00-07:00"
    assert len(result["calendars"]) == 2
    assert len(google.calls) == 2


def test_family_all_day_blocks_its_own_zone_and_overlaps_primary_local_day():
    snapshot = asyncio.run(fetch_selected_snapshot(Google(all_day=True), {}, FAMILY_ID, now=NOW))
    # Midnight Dec 31 UTC is 5pm Dec 30 Denver; the family all-day event already
    # belongs to the speaker's Dec 30 agenda and blocks that evening.
    agenda = read_agenda(snapshot, AgendaQuery(), now=NOW)
    family = next(e for e in agenda["events"] if e["calendar_name"] == "Family")
    assert family["all_day"] and family["calendar_timezone"] == "UTC"
    result = suggest_times(
        snapshot,
        ScheduleQuery(
            start="2026-12-30T16:00:00-07:00",
            end="2026-12-30T20:00:00-07:00",
            day_start=16,
            day_end=20,
        ),
        now=NOW,
    )
    assert result["suggestions"] == [
        {"start": "2026-12-30T16:00:00-07:00", "end": "2026-12-30T17:00:00-07:00"}
    ]


def test_secondary_failure_never_returns_partial_primary_only_snapshot():
    with pytest.raises(ValueError, match="denied"):
        asyncio.run(fetch_selected_snapshot(Google(fail_family=True), {}, FAMILY_ID, now=NOW))


def test_primary_only_remains_supported_and_selection_is_validated():
    google = Google()
    snapshot = asyncio.run(fetch_selected_snapshot(google, {}, now=NOW))
    assert len(snapshot["calendars"]) == 1 and snapshot["family_calendar_id"] is None
    assert len(google.calls) == 1
    assert (
        CalendarSelection(family_calendar_id="  " + FAMILY_ID + " ").family_calendar_id == FAMILY_ID
    )
    for bad in ("", "primary", "a b", "a\nb"):
        with pytest.raises(ValidationError):
            CalendarSelection(family_calendar_id=bad)


def test_selection_requires_authentication_and_csrf(client):
    assert (
        client.post("/api/calendar/connect", json={"family_calendar_id": "primary"}).status_code
        == 422
    )
    assert (
        client.post(
            "/api/calendar/connect",
            json={"family_calendar_id": FAMILY_ID},
            headers={"X-CSRF-Token": "wrong"},
        ).status_code
        == 403
    )
    client.cookies.clear()
    assert client.get("/api/calendar").status_code == 401


PERSONAL_ID = "personal@group.calendar.google.com"


class PersonalGoogle(Google):
    async def get(self, url, **kwargs):
        if quote(PERSONAL_ID, safe="") in url:
            self.calls.append(url)
            return Response(
                {
                    "summary": "Sam",
                    "timeZone": "America/Denver",
                    "items": [
                        {
                            "summary": "Sam Therapy",
                            "start": {"dateTime": "2027-01-08T12:00:00-07:00"},
                            "end": {"dateTime": "2027-01-08T13:00:00-07:00"},
                        }
                    ],
                }
            )
        return await super().get(url, **kwargs)


def test_additional_personal_calendar_is_searched_without_removing_family_or_primary():
    from household.scheduling import EventSearchQuery, search_calendar_events

    google = PersonalGoogle()
    data = asyncio.run(
        fetch_selected_snapshot(google, {}, FAMILY_ID, now=NOW, personal_calendar_id=PERSONAL_ID)
    )
    assert [c["name"] for c in data["calendars"]] == ["Personal", "Family", "Sam"]
    assert data["family_calendar_id"] == FAMILY_ID
    assert data["personal_calendar_id"] == PERSONAL_ID
    result = search_calendar_events(data, EventSearchQuery(query="therapy", limit=1), now=NOW)
    assert result["events"][0]["calendar_name"] == "Sam"
    assert result["events"][0]["start"] == "2027-01-08T12:00:00-07:00"
    assert len(google.calls) == 3


def test_duplicate_optional_calendars_are_fetched_once():
    google = Google()
    data = asyncio.run(
        fetch_selected_snapshot(google, {}, FAMILY_ID, now=NOW, personal_calendar_id=FAMILY_ID)
    )
    assert len(data["calendars"]) == 2
    assert len(google.calls) == 2


def test_partial_refresh_selection_preserves_other_saved_calendar(app, client, monkeypatch):
    from household.db import Database
    from psycopg.types.json import Jsonb
    from starlette.responses import RedirectResponse
    from test_calendar import seed

    _, user, _ = seed(app, client)
    db = Database(app.state.settings.database_url)
    with db.connect() as conn:
        conn.execute(
            "UPDATE calendar_snapshots SET snapshot=snapshot || %s WHERE user_id=%s",
            (
                Jsonb({"family_calendar_id": FAMILY_ID, "personal_calendar_id": PERSONAL_ID}),
                user["id"],
            ),
        )
    choices = []

    async def redirect(request, *args, **kwargs):
        choices.append(
            (request.session["calendar_family_id"], request.session["calendar_personal_id"])
        )
        return RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth")

    monkeypatch.setattr(app.state.calendar_google, "authorize_redirect", redirect)
    assert (
        client.post("/api/calendar/connect", json={"family_calendar_id": None}).status_code == 200
    )
    assert choices[-1] == (None, PERSONAL_ID)
    assert (
        client.post("/api/calendar/connect", json={"personal_calendar_id": None}).status_code == 200
    )
    assert choices[-1] == (FAMILY_ID, None)
    assert client.post("/api/calendar/connect").status_code == 200
    assert choices[-1] == (FAMILY_ID, PERSONAL_ID)
