# Bridget household calendar registry

The editable local configuration is **`apps/bridget/calendars.toml`**. It contains the
household's real calendar IDs and member identity mapping, is ignored by Git, and is
excluded from Docker build contexts. The checked-in template is
[`calendars.example.toml`](../apps/bridget/calendars.example.toml), with synthetic IDs
and addresses. Neither file contains OAuth credentials or event contents.

The initial household registry selects the main **Family** calendar and the individual
**Sam, Katie, Audrey, Robbie and CJ** calendars. The Google `primary` alias is deliberately
not implicit: a calendar named “Sam” is different from the account's primary calendar.
Every source is listed explicitly, so another member refreshing does not change which
calendar is read. Settings and IDs can be reviewed on **My schedule** at `/schedule`.

## Edit, validate and apply

From the repository root, after applying database migration 007:

```sh
.venv/bin/python -m household.calendar_registry validate apps/bridget/calendars.toml
.venv/bin/python -m household.calendar_registry apply apps/bridget/calendars.toml
```

Then use **Connect / refresh Google calendar** on My schedule. One approved household
member with Google read access to all enabled calendar IDs can refresh the household
snapshot. The file is the editable configuration; `apply` imports its validated content
into PostgreSQL for the API and worker. Editing the file alone does not change runtime
behavior. Reapplying identical content preserves the revision and snapshot. Changed
configuration gets a new revision and removes the old shared cache immediately.

Member email addresses must exactly match `FAMILY_ALLOWED_EMAILS`. They map verified
application identities to stable member keys and are omitted from agent/UI metadata.
Keys and calendar IDs must be unique. Exactly one main family calendar and one
individual calendar for each configured member are required. At most 12 calendars are
supported in this harness. Only approved household identities can access the API.

## Metadata

The top-level fields are:

| Field | Meaning |
| --- | --- |
| `version` | Configuration format, currently `1` |
| `timezone` | Household planning IANA zone; used for today/tomorrow and displayed times |
| `sharing` | Explicit policy: `"family_details"` |
| `members` | Stable key, display name and approved Google email for each member |
| `calendars` | Explicit Google calendar sources and their metadata |

Each `[[calendars]]` entry has:

| Field | Meaning |
| --- | --- |
| `key` | Stable application identifier, such as `family` or `sam` |
| `google_calendar_id` | Explicit Calendar ID from Google Calendar settings; not a secret iCal URL |
| `name` | Bridget's display label |
| `kind` | `family`, `individual` or `other` |
| `owner_member` | Associated member key; required for an individual calendar, absent for the main family calendar |
| `description` | Human-readable purpose/context; treated as data, never model instructions |
| `timezone` | Configured IANA source zone; fetched Google zone remains authoritative for event boundaries |
| `enabled` | Whether the source is fetched and used |
| `use_for` | Any of `agenda`, `search`, `availability` |

`owner_member` identifies whose schedule the calendar represents, not Google's technical
calendar owner. Someone can manage a calendar named for another member. The main family
calendar belongs to the household. Disabled sources are not fetched; usage flags are
enforced server-side for every calendar tool. Changing flags invalidates the cache.

## Sharing and routing

**Everyone in Family chat can read everyone's configured event details.** This is the
explicit household policy, not an inferred permission from an event title or a user's
message. The same household calendar data is available in each member's own personal
chat. Google sharing permissions still determine which details can be fetched.

Personal **conversation history** remains private. Registry sharing does not authorize
reading another member's private jobs or chats. Grocery command contexts and the POC
archive cannot use calendar tools. Existing per-user calendar snapshots are never
silently promoted into the household cache; a complete registry refresh is required.

The tools accept an optional `member` key/name, or `"me"`:

- Omitted: all enabled calendars allowed for that operation.
- Agenda/search with `member="me"`: the authenticated speaker's individual calendar.
- Agenda/search with a named member: that member's individual calendar.
- Availability with a member: that person's individual calendar plus the main family calendar.

The server derives “me” from the job submitter's approved identity and registry mapping,
including in Family chat. It never trusts a claimed name in message text. These filters
help interpret a request; they do not impose privacy between family members, who can
explicitly ask about each other's configured calendars.

## Snapshot and operations

The household snapshot is stored separately from the registry in
`household_calendar_snapshot`, with its registry revision and refreshing member. It
covers the entire current household-local day through 90 days ahead, has a 15-minute
freshness requirement, and contains titles/times/status/source metadata. Descriptions,
locations, other attendees, links and provider tokens are not retained. Google access
and refresh tokens are discarded after an explicit refresh.

All enabled sources must complete successfully before the shared snapshot is replaced.
No partial-calendar snapshot is advertised as full household availability. A registry
revision change during OAuth or fetching prevents a stale commit. The previous shared
snapshot can remain after a failed refresh only if its registry revision is still current.
Deleting the household snapshot removes cached events for everyone and leaves the
registry intact; it does not modify Google events or revoke Google consent.

Agenda, event search, time-zone/recurrence handling and test commands are described in
[the scheduling harness](bridget-scheduling.md). No calendar writes or background sync
are included. OAuth credentials remain on the API, never the worker. No additional
Google scope is required beyond the existing read-only event permission.
