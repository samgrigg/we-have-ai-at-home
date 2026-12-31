"""Explicit OAuth refresh; provider tokens are never persisted or given to the worker."""

from datetime import UTC, datetime, time, timedelta
from importlib.resources import files
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fastapi import Depends, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, field_validator

from household.calendar_registry import (
    load_registry,
    read_household_snapshot,
    registry_metadata,
    snapshot_for_use,
)
from household.scheduling import (
    SEARCH_HORIZON_DAYS,
    AgendaQuery,
    EventSearchQuery,
    ScheduleQuery,
    busy_intervals,
    calendar_time_context,
    event_time,
    read_agenda,
    search_calendar_events,
    snapshot_calendars,
    suggest_times,
)

CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events.readonly"
EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"


class CalendarSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    family_calendar_id: str | None = Field(default=None, max_length=1024)
    personal_calendar_id: str | None = Field(default=None, max_length=1024)

    @field_validator("family_calendar_id", "personal_calendar_id")
    @classmethod
    def validate_calendar(cls, value):
        if value is None:
            return None
        value = value.strip()
        if not value or value == "primary" or any(c.isspace() or ord(c) < 32 for c in value):
            raise ValueError("Enter the calendar's Calendar ID, or leave it blank")
        return value


async def fetch_snapshot(google, token, now=None, *, calendar_id="primary", window_timezone=None):
    now = now or datetime.now(UTC)
    end = now + timedelta(days=SEARCH_HORIZON_DAYS)
    params = {
        # Calendar zone arrives in the response. Include enough history to cover
        # today's local midnight in every IANA zone, including earlier events.
        "timeMin": (now - timedelta(days=2)).isoformat(),
        "timeMax": end.isoformat(),
        "singleEvents": "true",
        "orderBy": "startTime",
        "maxResults": 250,
    }
    events = []
    timezone = None
    calendar_name = None
    for _ in range(20):
        url = "https://www.googleapis.com/calendar/v3/calendars/" + quote(calendar_id, safe="")
        response = await google.get(url + "/events", token=token, params=params, timeout=15)
        response.raise_for_status()
        page = response.json()
        timezone = timezone or page["timeZone"]
        calendar_name = calendar_name or page.get("summary")
        for event in page.get("items", []):
            # Keep titles for private agenda reads; omit descriptions and other people.
            events.append(
                {k: event[k] for k in ("start", "end", "status", "transparency") if k in event}
            )
            if event.get("status") != "cancelled":
                events[-1]["summary"] = str(event.get("summary") or "Untitled event")[:300]
            events[-1]["attendees"] = [
                {"self": True, "responseStatus": attendee.get("responseStatus")}
                for attendee in event.get("attendees", [])
                if attendee.get("self")
            ]
        if not page.get("nextPageToken"):
            busy_intervals(events, timezone)  # Validate before replacing a previous snapshot.
            zone = ZoneInfo(timezone)
            display_zone = ZoneInfo(window_timezone or timezone)
            start = datetime.combine(
                now.astimezone(display_zone).date(), time(), display_zone
            ).astimezone(UTC)
            events = [
                event
                for event in events
                if event.get("status") != "cancelled"
                and event_time(event["end"], zone) > start
                and event_time(event["start"], zone) < end
            ]
            return {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "fetched_at": now.isoformat(),
                "timezone": timezone,
                "events": events,
                "agenda_version": 1,
                "search_version": 1,
                "source": {
                    "id": calendar_id,
                    "name": str(
                        calendar_name
                        or ("Primary calendar" if calendar_id == "primary" else "Family calendar")
                    )[:150],
                    "timezone": timezone,
                },
            }
        params["pageToken"] = page["nextPageToken"]
    raise ValueError("Calendar exceeds this harness's bounded event limit")


async def fetch_selected_snapshot(
    google, token, family_calendar_id=None, now=None, *, personal_calendar_id=None
):
    now = now or datetime.now(UTC)
    primary = await fetch_snapshot(google, token, now)
    snapshots = [primary]
    for calendar_id in dict.fromkeys(
        value for value in (family_calendar_id, personal_calendar_id) if value
    ):
        snapshots.append(
            await fetch_snapshot(
                google,
                token,
                now,
                calendar_id=calendar_id,
                window_timezone=primary["timezone"],
            )
        )
    events = []
    for snapshot in snapshots:
        source = snapshot["source"]
        for event in snapshot["events"]:
            events.append(
                {
                    **event,
                    "calendar_id": source["id"],
                    "calendar_name": source["name"],
                    "calendar_timezone": source["timezone"],
                }
            )
    return {
        **primary,
        "events": events,
        "calendars": [s["source"] for s in snapshots],
        "family_calendar_id": family_calendar_id,
        "personal_calendar_id": personal_calendar_id,
    }


async def fetch_registry_snapshot(google, token, registry, now=None):
    now = now or datetime.now(UTC)
    metadata = registry_metadata(registry)
    snapshots = []
    sources = []
    events = []
    for entry in metadata["calendars"]:
        if not entry["enabled"]:
            continue
        snapshot = await fetch_snapshot(
            google,
            token,
            now,
            calendar_id=entry["google_calendar_id"],
            window_timezone=metadata["timezone"],
        )
        source = {
            **entry,
            "configured_timezone": entry["timezone"],
            "timezone": snapshot["timezone"],
            "provider_name": snapshot["source"]["name"],
        }
        sources.append(source)
        snapshots.append(snapshot)
        for event in snapshot["events"]:
            events.append(
                {
                    **event,
                    "calendar_id": source["id"],
                    "calendar_key": source["key"],
                    "calendar_name": source["name"],
                    "calendar_kind": source["kind"],
                    "calendar_timezone": source["timezone"],
                    "owner_member": source["owner_member"],
                    "owner_name": source["owner_name"],
                }
            )
    if not snapshots:
        raise ValueError("No enabled household calendars")
    return {
        **{
            k: snapshots[0][k]
            for k in ("start", "end", "fetched_at", "agenda_version", "search_version")
        },
        "timezone": metadata["timezone"],
        "events": events,
        "calendars": sources,
        "members": metadata["members"],
        "sharing": metadata["sharing"],
        "registry_revision": registry["revision"],
        "household_registry": True,
    }


def read_snapshot(conn, user_id):
    row = conn.execute(
        "SELECT snapshot FROM calendar_snapshots WHERE user_id=%s", (user_id,)
    ).fetchone()
    if not row:
        raise ValueError("Connect your calendar at /schedule first")
    return row["snapshot"]


def calendar_job(conn, job_id):
    job = conn.execute(
        "SELECT j.submitted_by,c.visibility,c.purpose,c.owner_user_id,u.email "
        "FROM jobs j JOIN conversations c ON c.id=j.conversation_id "
        "JOIN users u ON u.id=j.submitted_by WHERE j.id=%s",
        (job_id,),
    ).fetchone()
    if (
        not job
        or job["purpose"] != "chat"
        or job["visibility"] not in {"private", "family"}
        or (job["visibility"] == "private" and job["owner_user_id"] != job["submitted_by"])
    ):
        raise ValueError("Use your own personal chat or the Family chat for calendar reads")
    return job


def speaker_member(registry, email):
    member = next(
        (m["key"] for m in registry["configuration"]["members"] if m["email"] == email), None
    )
    if member is None:
        raise ValueError("The requesting member is not configured in the calendar registry")
    return member


def calendar_context_for_job(db, job_id):
    # Read only the speaker's zone, never event contents or another member's metadata.
    # Use a separate connection so checkpoint pipelines cannot overlap this query.
    with db.connect() as conn:
        registry = load_registry(conn)
        if registry:
            try:
                job = calendar_job(conn, job_id)
            except ValueError:
                return None
            metadata = registry_metadata(registry)
            return {
                **calendar_time_context(metadata["timezone"]),
                "household_registry": True,
                "sharing": metadata["sharing"],
                "members": metadata["members"],
                "speaker_member": speaker_member(registry, job["email"]),
                "calendars": [c for c in metadata["calendars"] if c["enabled"]],
            }
        row = conn.execute(
            "SELECT s.snapshot->>'timezone' AS timezone, s.snapshot->'calendars' AS calendars "
            "FROM jobs j "
            "JOIN conversations c ON c.id=j.conversation_id "
            "JOIN calendar_snapshots s ON s.user_id=j.submitted_by "
            "WHERE j.id=%s AND c.visibility='private' AND c.purpose='chat' "
            "AND c.owner_user_id=j.submitted_by",
            (job_id,),
        ).fetchone()
    if not row:
        return None
    return {
        **calendar_time_context(row["timezone"]),
        "calendars": row["calendars"] or snapshot_calendars({}),
    }


def calendar_tool(conn, job_id, args, name="suggest_calendar_times"):
    queries = {
        "list_calendar_events": AgendaQuery,
        "suggest_calendar_times": ScheduleQuery,
        "search_calendar_events": EventSearchQuery,
    }
    query = queries[name].model_validate(args)
    job = calendar_job(conn, job_id)
    registry = load_registry(conn)
    if not registry and job["visibility"] != "private":
        raise ValueError("Use your own personal chat for private calendar reads")
    use = {
        "list_calendar_events": "agenda",
        "suggest_calendar_times": "availability",
        "search_calendar_events": "search",
    }[name]
    snapshot = (
        read_household_snapshot(conn, registry)
        if registry
        else read_snapshot(conn, job["submitted_by"])
    )
    snapshot = snapshot_for_use(
        snapshot,
        use,
        query.member,
        speaker=speaker_member(registry, job["email"]) if registry else None,
    )
    reader = {
        "list_calendar_events": read_agenda,
        "suggest_calendar_times": suggest_times,
        "search_calendar_events": search_calendar_events,
    }[name]
    return reader(snapshot, query)


def configure_calendar_routes(app, db, auth, settings):
    google = app.state.oauth.register(
        "google_calendar",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret.get_secret_value(),
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={
            "scope": "openid email profile " + CALENDAR_SCOPE,
            "code_challenge_method": "S256",
        },
    )
    app.state.calendar_google = google
    authenticated = Depends(auth.current)

    @app.get("/api/calendar/registry")
    def configured_calendars(user=authenticated):
        with db.connect() as conn:
            registry = load_registry(conn)
        return {"configured": bool(registry), **(registry_metadata(registry) if registry else {})}

    @app.get("/schedule")
    def page(request: Request):
        if not auth.lookup(request.cookies.get("household_session")):
            return RedirectResponse("/signin", status_code=303)
        return FileResponse(str(files("household").joinpath("static/schedule.html")))

    @app.post("/api/calendar/connect")
    async def connect(
        request: Request, selection: CalendarSelection | None = None, user=authenticated
    ):
        request.session["calendar_user"] = str(user["id"])
        with db.connect() as conn:
            registry = load_registry(conn)
            try:
                previous = read_snapshot(conn, user["id"])
            except ValueError:
                previous = {}
        request.session["calendar_registry_revision"] = registry["revision"] if registry else None
        if registry and selection and any(selection.model_dump(exclude_unset=True).values()):
            raise HTTPException(409, "Calendar IDs are managed in the household registry")
        # Omitted fields preserve saved selections. Explicit null removes one.
        selected = {
            key: previous.get(key) for key in ("family_calendar_id", "personal_calendar_id")
        }
        if selection is not None:
            selected.update(selection.model_dump(exclude_unset=True))
        family_id = selected["family_calendar_id"]
        request.session["calendar_family_id"] = family_id
        request.session["calendar_personal_id"] = selected["personal_calendar_id"]
        response = await google.authorize_redirect(
            request,
            settings.public_base_url + "/auth/calendar/callback",
            prompt="select_account",
            access_type="online",
        )
        return {"url": response.headers["location"]}

    @app.get("/auth/calendar/callback")
    async def callback(request: Request, user=authenticated):
        try:
            expected = request.session.pop("calendar_user", None)
            family_id = request.session.pop("calendar_family_id", None)
            personal_id = request.session.pop("calendar_personal_id", None)
            registry_revision = request.session.pop("calendar_registry_revision", None)
            if expected != str(user["id"]):
                raise ValueError("Account changed during calendar connection")
            token = await google.authorize_access_token(request)
            claims = token.get("userinfo", {})
            with db.connect() as conn:
                identity = conn.execute(
                    "SELECT google_subject FROM users WHERE id=%s", (user["id"],)
                ).fetchone()
            if (
                not token.get("id_token")
                or claims.get("sub") != identity["google_subject"]
                or claims.get("email_verified") is not True
            ):
                raise ValueError("Connect the same Google account used to sign in")
            if CALENDAR_SCOPE not in token.get("scope", "").split():
                raise ValueError("Calendar read permission was not granted")
            with db.connect() as conn:
                registry = load_registry(conn)
            if (registry["revision"] if registry else None) != registry_revision:
                raise ValueError("Calendar registry changed; start a new refresh")
            snapshot = (
                await fetch_registry_snapshot(google, token, registry)
                if registry
                else await fetch_selected_snapshot(
                    google, token, family_id, personal_calendar_id=personal_id
                )
            )
            with db.connect() as conn:
                conn.execute("SELECT pg_advisory_xact_lock(728346131)")
                current = load_registry(conn)
                if (current["revision"] if current else None) != registry_revision:
                    raise ValueError("Calendar registry changed during refresh")
                if registry:
                    conn.execute(
                        "INSERT INTO household_calendar_snapshot"
                        "(singleton,registry_revision,snapshot,refreshed_by) "
                        "VALUES (true,%s,%s,%s) ON CONFLICT (singleton) DO UPDATE SET "
                        "registry_revision=EXCLUDED.registry_revision,snapshot=EXCLUDED.snapshot,"
                        "refreshed_by=EXCLUDED.refreshed_by,updated_at=now()",
                        (registry_revision, Jsonb(snapshot), user["id"]),
                    )
                else:
                    conn.execute(
                        "INSERT INTO calendar_snapshots(user_id,snapshot) VALUES (%s,%s) "
                        "ON CONFLICT (user_id) DO UPDATE SET snapshot=EXCLUDED.snapshot",
                        (user["id"], Jsonb(snapshot)),
                    )
        except Exception:
            # No tokens, event data, authorization codes or provider errors in logs/responses.
            raise HTTPException(
                400,
                "Calendar connection failed. Use the same Google account, "
                "grant read access, and check that every selected calendar is readable. "
                "The previous snapshot has been preserved.",
            ) from None
        return RedirectResponse("/schedule", status_code=303)

    @app.get("/api/calendar")
    def status(user=authenticated):
        with db.connect() as conn:
            registry = load_registry(conn)
            try:
                snapshot = (
                    read_household_snapshot(conn, registry)
                    if registry
                    else read_snapshot(conn, user["id"])
                )
            except ValueError:
                return (
                    {"connected": False, "registry_configured": True}
                    if registry
                    else {"connected": False}
                )
        return {
            "connected": True,
            "registry_configured": bool(registry),
            "calendars": snapshot_calendars(snapshot),
            "family_calendar_id": snapshot.get("family_calendar_id"),
            "personal_calendar_id": snapshot.get("personal_calendar_id"),
            **{k: snapshot[k] for k in ("start", "end", "fetched_at", "timezone")},
        }

    @app.post("/api/calendar/suggestions")
    def suggestions(query: ScheduleQuery, user=authenticated):
        with db.connect() as conn:
            try:
                registry = load_registry(conn)
                snapshot = (
                    read_household_snapshot(conn, registry)
                    if registry
                    else read_snapshot(conn, user["id"])
                )
                return suggest_times(
                    snapshot_for_use(
                        snapshot,
                        "availability",
                        query.member,
                        speaker=speaker_member(registry, user["email"]) if registry else None,
                    ),
                    query,
                )
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from None

    @app.delete("/api/calendar", status_code=204)
    def disconnect(request: Request, user=authenticated):
        request.session.pop("calendar_user", None)
        request.session.pop("calendar_family_id", None)
        request.session.pop("calendar_personal_id", None)
        request.session.pop("calendar_registry_revision", None)
        with db.connect() as conn:
            if load_registry(conn):
                conn.execute("DELETE FROM household_calendar_snapshot")
            else:
                conn.execute("DELETE FROM calendar_snapshots WHERE user_id=%s", (user["id"],))
