"""Validated household calendar configuration, separate from OAuth and event caches."""

import argparse
import tomllib
from pathlib import Path
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

KEY_PATTERN = r"^[a-z][a-z0-9_-]{0,39}$"
USES = Literal["agenda", "search", "availability"]


class Member(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(pattern=KEY_PATTERN)
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def email_key(cls, value):
        return value.strip().lower()


class CalendarEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(pattern=KEY_PATTERN)
    google_calendar_id: str = Field(min_length=1, max_length=1024)
    name: str = Field(min_length=1, max_length=150)
    kind: Literal["family", "individual", "other"]
    owner_member: str | None = None
    description: str = Field(default="", max_length=500)
    timezone: str
    enabled: bool = True
    use_for: list[USES] = Field(
        default_factory=lambda: ["agenda", "search", "availability"], min_length=1, max_length=3
    )

    @field_validator("google_calendar_id")
    @classmethod
    def explicit_id(cls, value):
        if (
            value == "primary"
            or value != value.strip()
            or any(c.isspace() or ord(c) < 32 for c in value)
        ):
            raise ValueError(
                "Use an explicit Google Calendar ID, not the per-account primary alias"
            )
        return value

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Use a valid IANA time zone") from None
        return value

    @field_validator("use_for")
    @classmethod
    def unique_uses(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("Calendar uses must be distinct")
        return value


class HouseholdCalendarRegistry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    timezone: str
    sharing: Literal["family_details"]
    members: list[Member] = Field(min_length=1, max_length=12)
    calendars: list[CalendarEntry] = Field(min_length=1, max_length=12)

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value):
        return CalendarEntry.valid_zone(value)

    @model_validator(mode="after")
    def references(self):
        for values in (
            [m.key for m in self.members],
            [m.email for m in self.members],
            [m.name.casefold() for m in self.members],
            [c.key for c in self.calendars],
            [c.google_calendar_id for c in self.calendars],
        ):
            if len(values) != len(set(values)):
                raise ValueError("Member keys/names/emails and calendar keys/IDs must be distinct")
        keys = {m.key for m in self.members}
        if sum(c.kind == "family" for c in self.calendars) != 1:
            raise ValueError("Configure exactly one main family calendar")
        owners = []
        for calendar in self.calendars:
            if calendar.owner_member is not None and calendar.owner_member not in keys:
                raise ValueError("A calendar refers to an unknown member")
            if calendar.kind == "individual":
                if calendar.owner_member is None:
                    raise ValueError("An individual calendar requires an owner_member")
                owners.append(calendar.owner_member)
            if calendar.kind == "family" and calendar.owner_member is not None:
                raise ValueError("The main family calendar belongs to the household")
        if set(owners) != keys or len(owners) != len(keys):
            raise ValueError("Configure exactly one individual calendar for each member")
        if not any(c.enabled for c in self.calendars):
            raise ValueError("Enable at least one calendar")
        return self


def load_registry(conn):
    row = conn.execute("SELECT revision,configuration FROM household_calendar_registry").fetchone()
    if not row:
        return None
    config = HouseholdCalendarRegistry.model_validate(row["configuration"])
    return {"revision": str(row["revision"]), "configuration": config.model_dump(mode="json")}


def registry_metadata(registry):
    config = registry["configuration"]
    names = {m["key"]: m["name"] for m in config["members"]}
    return {
        "revision": registry["revision"],
        "timezone": config["timezone"],
        "sharing": config["sharing"],
        "members": [{"key": m["key"], "name": m["name"]} for m in config["members"]],
        "calendars": [
            {
                **c,
                "id": c["google_calendar_id"],
                "owner_name": names.get(c["owner_member"]),
                "visibility": "household_details",
            }
            for c in config["calendars"]
        ],
    }


def apply_registry(db, config, allowed_emails):
    if {m.email for m in config.members} != set(allowed_emails):
        raise ValueError("Registry members must exactly match FAMILY_ALLOWED_EMAILS")
    payload = config.model_dump(mode="json")
    with db.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(728346131)")
        current = load_registry(conn)
        if current and current["configuration"] == payload:
            return current["revision"]
        revision = uuid4()
        conn.execute(
            "INSERT INTO household_calendar_registry(singleton,revision,configuration) "
            "VALUES (true,%s,%s) ON CONFLICT (singleton) DO UPDATE "
            "SET revision=EXCLUDED.revision,configuration=EXCLUDED.configuration,updated_at=now()",
            (revision, Jsonb(payload)),
        )
        # Never serve cached events after their calendar selection or metadata changes.
        conn.execute("DELETE FROM household_calendar_snapshot")
    return str(revision)


def read_household_snapshot(conn, registry):
    row = conn.execute(
        "SELECT registry_revision,snapshot FROM household_calendar_snapshot"
    ).fetchone()
    if not row or str(row["registry_revision"]) != registry["revision"]:
        raise ValueError("Refresh the household calendars at /schedule for the current registry")
    return row["snapshot"]


def snapshot_for_use(snapshot, use, member=None, *, speaker=None):
    if not snapshot.get("household_registry"):
        if member:
            raise ValueError("Member-specific calendar reads require the household registry")
        return snapshot
    known = {m["key"]: m["key"] for m in snapshot["members"]}
    known.update({m["name"].casefold(): m["key"] for m in snapshot["members"]})
    target = None
    if member:
        requested = member.strip().casefold()
        target = speaker if requested == "me" else known.get(requested)
        if target not in {m["key"] for m in snapshot["members"]}:
            raise ValueError(
                "Choose a configured household member, or omit member to read all calendars "
                "including the shared Family calendar. A calendar name is not a member."
            )
    calendars = [
        c
        for c in snapshot["calendars"]
        if use in c["use_for"]
        and (
            target is None
            or c["owner_member"] == target
            or (use == "availability" and c["kind"] == "family")
        )
    ]
    if not calendars:
        raise ValueError("No enabled calendars are configured for this member and use")
    keys = {c["key"] for c in calendars}
    return {
        **snapshot,
        "calendars": calendars,
        "events": [e for e in snapshot["events"] if e["calendar_key"] in keys],
    }


def main():
    from household.config import Settings
    from household.db import Database

    parser = argparse.ArgumentParser(description="Validate or apply Bridget's household calendars")
    parser.add_argument("command", choices=["validate", "apply"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        config = HouseholdCalendarRegistry.model_validate(tomllib.loads(args.path.read_text()))
        settings = Settings()
        if {m.email for m in config.members} != settings.family_emails:
            raise ValueError("Registry members must exactly match FAMILY_ALLOWED_EMAILS")
        if args.command == "apply":
            apply_registry(Database(settings.database_url), config, settings.family_emails)
        print(f"Calendar registry {args.command} complete: {len(config.calendars)} calendars")
    except ValidationError as exc:
        parser.exit(2, "Invalid registry: " + "; ".join(e["msg"] for e in exc.errors()) + "\n")
    except (ValueError, OSError) as exc:
        parser.exit(2, str(exc) + "\n")


if __name__ == "__main__":
    main()
