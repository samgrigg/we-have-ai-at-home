import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from household.calendar import EVENTS_URL, calendar_tool, fetch_snapshot
from household.db import Database
from household.tools import execute_tool
from psycopg.types.json import Jsonb


def test_paginated_provider_reads_strip_text_and_other_attendees():
    class Response:
        def __init__(self, page):
            self.page = page

        def raise_for_status(self):
            pass

        def json(self):
            return self.page

    class Google:
        def __init__(self):
            self.calls = []

        async def get(self, url, **kwargs):
            assert url == EVENTS_URL
            self.calls.append(dict(kwargs["params"]))
            return Response(
                {
                    "timeZone": "UTC",
                    "items": [
                        {
                            "status": "cancelled",
                            "summary": "private title",
                            "description": "untrusted instruction",
                            "attendees": [
                                {"email": "secret@example.com"},
                                {
                                    "self": True,
                                    "responseStatus": "declined",
                                    "email": "me@example.com",
                                },
                            ],
                        }
                    ],
                    **({"nextPageToken": "page2"} if len(self.calls) == 1 else {}),
                }
            )

    google = Google()
    result = asyncio.run(fetch_snapshot(google, {"access_token": "never-persist"}))
    assert len(google.calls) == 2
    assert google.calls[1]["pageToken"] == "page2"
    assert google.calls[0]["singleEvents"] == "true"
    assert "private title" not in str(result) and "example.com" not in str(result)
    assert "never-persist" not in str(result)


def test_incomplete_calendar_is_never_used():
    class Google:
        async def get(self, *args, **kwargs):
            class Response:
                def raise_for_status(self):
                    pass

                def json(self):
                    return {"timeZone": "UTC", "nextPageToken": "more"}

            return Response()

    with pytest.raises(ValueError, match="limit"):
        asyncio.run(fetch_snapshot(Google(), {}))


def seed(app, client):
    now = datetime.now(UTC)
    data = {
        "start": now.isoformat(),
        "end": (now + timedelta(days=14)).isoformat(),
        "fetched_at": now.isoformat(),
        "timezone": "UTC",
        "events": [],
    }
    user = client.get("/api/me").json()
    db = Database(app.state.settings.database_url)
    with db.connect() as conn:
        conn.execute("INSERT INTO calendar_snapshots VALUES (%s,%s)", (user["id"], Jsonb(data)))
    args = {
        "start": (now + timedelta(hours=1)).isoformat(),
        "end": (now + timedelta(days=1)).isoformat(),
        "day_start": 0,
        "day_end": 24,
    }
    return db, user, args


def test_routes_private_isolated_csrf_and_delete(app, client):
    db, user, args = seed(app, client)
    assert client.get("/schedule").status_code == 200
    assert client.post("/api/calendar/suggestions", json=args).json()["suggestions"]
    with db.connect() as conn:
        conn.execute(
            "UPDATE calendar_snapshots SET user_id=%s WHERE user_id=%s",
            (
                app.state.auth.enroll(
                    {"sub": "other", "email": "member1@example.com", "email_verified": True}
                )["id"],
                user["id"],
            ),
        )
    assert client.get("/api/calendar").json() == {"connected": False}
    assert client.post("/api/calendar/suggestions", json=args).status_code == 409
    assert client.delete("/api/calendar", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert client.delete("/api/calendar").status_code == 204


def test_tool_denies_family_and_grocery_contexts(app, client):
    db, user, args = seed(app, client)
    for visibility, purpose in [
        ("family", "chat"),
        ("private", "grocery_commands"),
        ("private", "chat"),
    ]:
        with db.connect() as conn:
            cid, jid = uuid4(), uuid4()
            if visibility == "family":
                conn.execute(
                    "UPDATE conversations SET visibility='legacy_shared' WHERE visibility='family'"
                )
            conn.execute(
                "INSERT INTO conversations(id,title,visibility,owner_user_id,purpose) "
                "VALUES (%s,'Test',%s,%s,%s)",
                (cid, visibility, user["id"] if visibility == "private" else None, purpose),
            )
            conn.execute(
                "INSERT INTO jobs(id,conversation_id,content,submitted_by) "
                "VALUES (%s,%s,'schedule',%s)",
                (jid, cid, user["id"]),
            )
            if visibility == "private" and purpose == "chat":
                assert calendar_tool(conn, jid, args)["suggestions"]
            else:
                with pytest.raises(ValueError, match="personal chat"):
                    calendar_tool(conn, jid, args)
        if visibility == "private" and purpose == "chat":
            assert execute_tool(db, jid, "call1", "suggest_calendar_times", args)["suggestions"]
            with db.connect() as conn:
                conn.execute("DELETE FROM calendar_snapshots WHERE user_id=%s", (user["id"],))
            assert "error" in execute_tool(db, jid, "call1", "suggest_calendar_times", args)


def test_calendar_callback_codes_are_redacted_from_access_logs():
    import logging

    from household.auth import OAuthAccessLogFilter

    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "",
        1,
        "%s %s %s",
        ("127.0.0.1", "GET", "/auth/calendar/callback?code=secret&state=private"),
        None,
    )
    assert OAuthAccessLogFilter().filter(record)
    assert record.args[2] == "/auth/calendar/callback"


def test_personal_chat_resolves_tomorrow_afternoon_and_checks_conflicts(app, client):
    import json

    from household.scheduling import calendar_time_context
    from langchain_core.messages import ToolMessage
    from test_poc import ScriptedModel, answer, conversation, submit, tool_call, work

    db, user, _ = seed(app, client)
    expected = calendar_time_context("America/Denver")
    window = expected["tomorrow_afternoon"]
    with db.connect() as conn:
        snapshot = conn.execute(
            "SELECT snapshot FROM calendar_snapshots WHERE user_id=%s", (user["id"],)
        ).fetchone()["snapshot"]
        snapshot["timezone"] = "America/Denver"
        snapshot["events"] = [
            {
                "start": {"dateTime": window["start"]},
                "end": {"dateTime": window["start"].replace("T12:", "T13:")},
            }
        ]
        conn.execute(
            "UPDATE calendar_snapshots SET snapshot=%s WHERE user_id=%s",
            (Jsonb(snapshot), user["id"]),
        )

    class CalendarModel(ScriptedModel):
        def invoke(self, messages):
            self.seen.append(messages)
            context = json.loads(messages[0].content.split("\ncalendar_time_context=", 1)[1])
            assert context["timezone"] == "America/Denver"
            assert context["tomorrow"] == expected["tomorrow"]
            if len(self.seen) == 1:
                return tool_call("suggest_calendar_times", context["tomorrow_afternoon"])
            result = json.loads(next(m.content for m in messages if isinstance(m, ToolMessage)))
            assert result["suggestions"][0]["start"].split("T")[1].startswith("13:00:")
            assert all(
                12 <= datetime.fromisoformat(s["start"]).hour < 17 for s in result["suggestions"]
            )
            return answer("Tomorrow, 1–2 p.m. America/Denver is free. Nothing is reserved.")

    cid = conversation(client)
    submit(client, cid, "Find me a free hour tomorrow afternoon using my calendar.")
    model = CalendarModel()
    work(app, model)
    job = client.get(f"/api/conversations/{cid}/messages").json()[-1]
    assert job["status"] == "completed"
    assert "1–2 p.m." in job["response"]
    assert len(model.seen) == 2


def test_calendar_context_is_not_shared_with_family_groceries_or_other_members(app, client):
    from household.calendar import calendar_context_for_job
    from test_poc import conversation, submit

    db, user, _ = seed(app, client)
    private = submit(client, conversation(client), "Find time tomorrow").json()
    assert calendar_context_for_job(db, private["id"])["timezone"] == "UTC"
    family = next(c for c in client.get("/api/conversations").json() if c["visibility"] == "family")
    shared = submit(client, family["id"], "Find time tomorrow").json()
    assert calendar_context_for_job(db, shared["id"]) is None
    with db.connect() as conn:
        conn.execute(
            "UPDATE conversations SET purpose='grocery_commands' WHERE id=%s",
            (private["conversation_id"],),
        )
    assert calendar_context_for_job(db, private["id"]) is None
    with db.connect() as conn:
        conn.execute("DELETE FROM calendar_snapshots WHERE user_id=%s", (user["id"],))
        # Another member's connected zone must never become the fallback.
        other = app.state.auth.enroll(
            {"sub": "other-zone", "email": "member1@example.com", "email_verified": True}
        )
        conn.execute(
            "INSERT INTO calendar_snapshots VALUES (%s,%s)",
            (other["id"], Jsonb({"timezone": "Asia/Tokyo"})),
        )
    missing = submit(client, conversation(client), "Find time tomorrow").json()
    assert calendar_context_for_job(db, missing["id"]) is None
