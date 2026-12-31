import asyncio
import json
import tomllib
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from household.calendar import calendar_context_for_job, calendar_tool, fetch_registry_snapshot
from household.calendar_registry import (
    HouseholdCalendarRegistry,
    apply_registry,
    load_registry,
    read_household_snapshot,
    registry_metadata,
)
from household.db import Database
from psycopg.types.json import Jsonb
from pydantic import ValidationError


def config_data():
    return tomllib.loads((Path(__file__).parents[1] / "calendars.example.toml").read_text())


def config():
    return HouseholdCalendarRegistry.model_validate(config_data())


def seed_registry(app, client, configuration=None):
    configuration = configuration or config()
    db = Database(app.state.settings.database_url)
    revision = apply_registry(db, configuration, app.state.settings.family_emails)
    now = datetime.now(UTC)
    zone = ZoneInfo(configuration.timezone)
    tomorrow = now.astimezone(zone).date() + timedelta(days=1)
    start = datetime.combine(tomorrow, time(12), zone)
    metadata = registry_metadata(
        {"revision": revision, "configuration": configuration.model_dump()}
    )
    sources = [c for c in metadata["calendars"] if c["enabled"]]
    snapshot = {
        "start": (now - timedelta(days=1)).isoformat(),
        "end": (now + timedelta(days=90)).isoformat(),
        "fetched_at": now.isoformat(),
        "timezone": configuration.timezone,
        "agenda_version": 1,
        "search_version": 1,
        "household_registry": True,
        "registry_revision": revision,
        "sharing": "family_details",
        "members": metadata["members"],
        "calendars": sources,
        "events": [
            {
                "summary": "Sam Therapy" if c["key"] == "sam" else c["name"] + " event",
                "start": {"dateTime": start.isoformat()},
                "end": {"dateTime": (start + timedelta(hours=1)).isoformat()},
                "calendar_key": c["key"],
                "calendar_name": c["name"],
                "calendar_timezone": c["timezone"],
                "owner_member": c["owner_member"],
                "owner_name": c["owner_name"],
                "calendar_kind": c["kind"],
            }
            for c in sources
        ],
    }
    user = client.get("/api/me").json()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO household_calendar_snapshot(registry_revision,snapshot,refreshed_by) "
            "VALUES (%s,%s,%s)",
            (revision, Jsonb(snapshot), user["id"]),
        )
        family = conn.execute("SELECT id FROM conversations WHERE visibility='family'").fetchone()[
            "id"
        ]
    return db, revision, user, family, tomorrow, snapshot


def job(conn, cid, user_id):
    jid = uuid4()
    conn.execute(
        "INSERT INTO jobs(id,conversation_id,submitted_by,content,status,response) "
        "VALUES (%s,%s,%s,'calendar','completed','fixture')",
        (jid, cid, user_id),
    )
    return jid


@pytest.mark.parametrize(
    "invalid",
    [
        "unknown_owner",
        "missing_owner",
        "duplicate_id",
        "timezone",
        "sharing",
        "missing_individual",
        "extra_credential",
    ],
)
def test_registry_validates_metadata_ownership_and_explicit_sharing(invalid):
    data = config_data()
    if invalid == "unknown_owner":
        data["calendars"][1]["owner_member"] = "stranger"
    if invalid == "missing_owner":
        del data["calendars"][1]["owner_member"]
    if invalid == "duplicate_id":
        data["calendars"][1]["google_calendar_id"] = data["calendars"][0]["google_calendar_id"]
    if invalid == "timezone":
        data["timezone"] = "not/a/zone"
    if invalid == "sharing":
        data["sharing"] = "private"
    if invalid == "missing_individual":
        data["calendars"].pop()
    if invalid == "extra_credential":
        data["calendars"][0]["access_token"] = "never allowed"
    with pytest.raises(ValidationError):
        HouseholdCalendarRegistry.model_validate(data)


def test_apply_is_idempotent_and_registry_changes_invalidate_shared_cache(app, client):
    db, revision, user, _, _, _ = seed_registry(app, client)
    assert apply_registry(db, config(), app.state.settings.family_emails) == revision
    with db.connect() as conn:
        assert read_household_snapshot(conn, load_registry(conn))["household_registry"]
    changed = config().model_copy(deep=True)
    changed.calendars[0].description = "New metadata"
    updated = apply_registry(db, changed, app.state.settings.family_emails)
    assert updated != revision
    with db.connect() as conn:
        with pytest.raises(ValueError, match="current registry"):
            read_household_snapshot(conn, load_registry(conn))
    with pytest.raises(ValueError, match="FAMILY_ALLOWED_EMAILS"):
        apply_registry(db, config(), {"outsider@example.com"})


def test_registry_metadata_and_shared_snapshot_visible_to_approved_members_only(app, client):
    _, _, _, _, _, _ = seed_registry(app, client)
    registry = client.get("/api/calendar/registry").json()
    assert registry["configured"] and registry["sharing"] == "family_details"
    assert len(registry["calendars"]) == 6
    assert next(c for c in registry["calendars"] if c["key"] == "sam")["owner_name"] == "Sam"
    assert all("email" not in m for m in registry["members"])
    assert client.get("/api/calendar").json()["registry_configured"]
    client.cookies.clear()
    assert client.get("/api/calendar/registry").status_code == 401
    assert client.get("/api/calendar").status_code == 401


def test_family_chat_reads_all_calendars_and_member_queries_resolve_authenticated_speaker(
    app, client
):
    db, _, user, family, tomorrow, _ = seed_registry(app, client)
    other = app.state.auth.enroll(
        {
            "sub": "google-1",
            "email": "member1@example.com",
            "email_verified": True,
            "name": "Member 1",
        }
    )
    with db.connect() as conn:
        sam_job = job(conn, family, user["id"])
        katie_job = job(conn, family, other["id"])
        agenda = calendar_tool(conn, sam_job, {"day": tomorrow.isoformat()}, "list_calendar_events")
        assert len(agenda["events"]) == 6 and len(agenda["calendars"]) == 6
        result = calendar_tool(
            conn, sam_job, {"query": "therapy", "member": "me"}, "search_calendar_events"
        )
        assert result["events"][0]["calendar_name"] == "Sam"
        assert len(result["calendars"]) == 1
        result = calendar_tool(
            conn, katie_job, {"query": "event", "member": "me"}, "search_calendar_events"
        )
        assert [e["calendar_name"] for e in result["events"]] == ["Katie"]
        availability = calendar_tool(
            conn,
            katie_job,
            {
                "start": datetime.combine(
                    tomorrow, time(9), ZoneInfo("America/Denver")
                ).isoformat(),
                "end": datetime.combine(tomorrow, time(17), ZoneInfo("America/Denver")).isoformat(),
                "member": "me",
            },
            "suggest_calendar_times",
        )
        assert {c["key"] for c in availability["calendars"]} == {"family", "katie"}
    assert calendar_context_for_job(db, sam_job)["speaker_member"] == "sam"
    assert calendar_context_for_job(db, katie_job)["speaker_member"] == "katie"


def test_shared_calendar_access_does_not_grant_access_to_other_private_jobs_or_grocery_contexts(
    app, client
):
    from test_poc import conversation

    db, _, user, _, tomorrow, _ = seed_registry(app, client)
    other = app.state.auth.enroll(
        {"sub": "google-other", "email": "member1@example.com", "email_verified": True}
    )
    cid = conversation(client)
    with db.connect() as conn:
        foreign_job = job(conn, cid, other["id"])
        with pytest.raises(ValueError, match="own personal chat"):
            calendar_tool(conn, foreign_job, {"day": tomorrow.isoformat()}, "list_calendar_events")
        conn.execute("UPDATE conversations SET purpose='grocery_commands' WHERE id=%s", (cid,))
        grocery_job = job(conn, cid, user["id"])
        with pytest.raises(ValueError, match="own personal chat"):
            calendar_tool(conn, grocery_job, {}, "list_calendar_events")
    assert calendar_context_for_job(db, foreign_job) is None


def test_use_flags_and_disabled_calendars_are_enforced(app, client):
    cfg = config().model_copy(deep=True)
    next(c for c in cfg.calendars if c.key == "sam").use_for = ["agenda"]
    next(c for c in cfg.calendars if c.key == "robbie").enabled = False
    db, _, user, family, tomorrow, _ = seed_registry(app, client, cfg)
    with db.connect() as conn:
        jid = job(conn, family, user["id"])
        with pytest.raises(ValueError, match="No enabled calendars"):
            calendar_tool(conn, jid, {"query": "therapy", "member": "me"}, "search_calendar_events")
        agenda = calendar_tool(conn, jid, {"day": tomorrow.isoformat()}, "list_calendar_events")
        assert len(agenda["calendars"]) == 5
        assert not any(e["calendar_name"] == "Robbie" for e in agenda["events"])


def test_family_graph_uses_shared_registry_and_does_not_read_personal_history(app, client):
    from langchain_core.messages import ToolMessage
    from test_poc import ScriptedModel, answer, conversation, submit, tool_call, work

    db, _, user, family, tomorrow, _ = seed_registry(app, client)
    private = conversation(client)
    with db.connect() as conn:
        private_job = job(conn, private, user["id"])
        conn.execute(
            "UPDATE jobs SET content='private diary sentinel', "
            "response='private reply sentinel' WHERE id=%s",
            (private_job,),
        )
    submit(client, str(family), "What is on our family calendars tomorrow?")
    model = ScriptedModel(
        tool_call("list_calendar_events", {"day": tomorrow.isoformat()}),
        answer("The family and all five individual calendars have events."),
    )
    work(app, model)
    context = json.loads(model.seen[0][0].content.split("\ncalendar_time_context=", 1)[1])
    assert context["household_registry"] and context["sharing"] == "family_details"
    assert len(context["members"]) == 5 and len(context["calendars"]) == 6
    assert all(
        "private diary sentinel" not in m.content and "private reply sentinel" not in m.content
        for m in model.seen[-1]
    )
    result = json.loads(next(m.content for m in model.seen[-1] if isinstance(m, ToolMessage)))
    assert len(result["events"]) == 6
    assert client.get(f"/api/conversations/{family}/messages").json()[-1]["status"] == "completed"


def test_registry_refresh_is_all_or_nothing_and_marks_owner_metadata():
    cfg = config()
    registry = {"revision": str(uuid4()), "configuration": cfg.model_dump()}
    calls = []

    class Google:
        async def get(self, url, **kwargs):
            calls.append(url)

            class Response:
                def raise_for_status(self):
                    pass

                def json(self):
                    return {"summary": "provider label", "timeZone": "America/Denver", "items": []}

            return Response()

    result = asyncio.run(fetch_registry_snapshot(Google(), {}, registry))
    assert len(calls) == 6 and len(result["calendars"]) == 6
    assert {c["owner_member"] for c in result["calendars"]} == {
        None,
        "sam",
        "katie",
        "audrey",
        "robbie",
        "cj",
    }
    assert all("email" not in m for m in result["members"])

    class FailingGoogle(Google):
        async def get(self, url, **kwargs):
            if "katie" in url:
                raise ValueError("No Google access")
            return await super().get(url, **kwargs)

    with pytest.raises(ValueError, match="No Google access"):
        asyncio.run(fetch_registry_snapshot(FailingGoogle(), {}, registry))


def test_missing_stale_or_changed_shared_cache_never_falls_back_to_private_cache(app, client):
    db, _, user, family, _, snapshot = seed_registry(app, client)
    with db.connect() as conn:
        jid = job(conn, family, user["id"])
        snapshot["fetched_at"] = (datetime.now(UTC) - timedelta(minutes=16)).isoformat()
        conn.execute("UPDATE household_calendar_snapshot SET snapshot=%s", (Jsonb(snapshot),))
        with pytest.raises(ValueError, match="stale"):
            calendar_tool(conn, jid, {}, "list_calendar_events")
        conn.execute("DELETE FROM household_calendar_snapshot")
        conn.execute("INSERT INTO calendar_snapshots VALUES (%s,%s)", (user["id"], Jsonb(snapshot)))
        with pytest.raises(ValueError, match="current registry"):
            calendar_tool(conn, jid, {}, "list_calendar_events")
    assert not client.get("/api/calendar").json()["connected"]
