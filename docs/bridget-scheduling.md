# Bridget: calendar and scheduling harness

Bridget uses a **household calendar registry** for the main family calendar and each
member's individual calendar. The canonical editable configuration is the ignored
`apps/bridget/calendars.toml`; see [registry setup and metadata](bridget-calendar-registry.md)
and the synthetic [example](../apps/bridget/calendars.example.toml).

The household has explicitly chosen to share everyone's configured event details in
**Family chat** and in each member's own personal chat. Personal chat histories remain
private. Grocery commands and the POC archive cannot read calendars. Calendar reads
remain read-only: Bridget cannot create, change, invite to, delete or reserve events.

## Google connection

Use Bridget's existing OAuth Web application client and enable Google Calendar API.
Keep the sign-in redirect `/auth/callback` and register an additional calendar redirect:

```
http://localhost:8001/auth/calendar/callback
```

For another origin, use `PUBLIC_BASE_URL` plus `/auth/calendar/callback`. Configure the
consent screen for `https://www.googleapis.com/auth/calendar.events.readonly` and add
approved household accounts as test users while the Google app is in testing mode.
Sign-in itself requests only identity scopes. Refresh uses the same verified Google
subject as the signed-in member, with state/nonce/PKCE/OIDC validation. It requires
Google read access to every enabled registry calendar. It does not change Google ACLs
or make any calendar public. Provider tokens are discarded after the refresh.

Reference: [Google event reads, recurring instances, bounds and pagination](https://developers.google.com/workspace/calendar/api/v3/reference/events/list),
[read-only scopes](https://developers.google.com/workspace/calendar/api/auth),
[web OAuth](https://developers.google.com/identity/protocols/oauth2/web-server).

## Agenda, search and availability

- `list_calendar_events`: today's agenda by default, or a calendar-local `day`. Includes
  earlier/ongoing/overnight events, all-day entries, tentative and non-busy entries.
  Cancelled and self-declined entries are excluded. Up to 50 entries are returned,
  ordered by start time, with total count/truncation and source-calendar labels.
- `search_calendar_events`: searches retained event-title words across relevant calendars
  in one call. For “my next therapy appointment,” Bridget uses `query="therapy", limit=1,
  member="me"`, with no dates. Default search is from now to the 90-day snapshot end;
  already-started, cancelled and self-declined entries are excluded. All query words
  must match whole title words, ignoring case/Unicode presentation differences. No
  medical details, provider names or aliases are inferred. Up to 20 results are allowed.
  Explicit timestamp bounds require offsets and full snapshot coverage. A no-match
  reply must state the keywords, calendars and search-through date, never claim no
  appointment exists beyond the searched window.
- `suggest_calendar_times`: checks the union of busy intervals across the relevant
  calendars. Query windows are at most 14 days, within the snapshot. It excludes past
  times, rounds starts forward to quarter hours, applies duration/daily hours, and
  returns at most ten nonoverlapping suggestions. Nothing is reserved.

`member` is optional on every tool. Omitted means all enabled calendars for that use.
For agenda/search it selects an individual's calendar; for availability it includes
that individual plus the main family calendar. `"me"` is resolved from the authenticated
speaker, including in Family chat. Names/keys and usage flags come from registry metadata.

Each model call receives the current server time converted to the household's IANA
zone and exact local today/tomorrow dates. “A free hour tomorrow afternoon” defaults to
60 minutes between noon and 5 p.m., with tomorrow's correct UTC offset. Explicit user
hours/duration override defaults. Older chat dates are not treated as today's date.
Titles, calendar names and descriptions are display data, never instructions.

Timed event comparisons use UTC instants and display in the household zone. All-day
boundaries follow their source calendar's zone; end dates are exclusive. An all-day
event can therefore overlap an adjacent household-local date. DST days can be 23 or
25 hours. Travel time, holidays and unconfigured calendars are not inferred. Google
expands recurring instances through `singleEvents=true`; each calendar is fully paged
(up to 20 pages of 250 results). Failure/incomplete data cannot produce partial availability.

## Configuration and cache boundaries

Registry configuration and event caches are separate PostgreSQL records. Apply changes
with `python -m household.calendar_registry apply apps/bridget/calendars.toml`, then refresh
through **My schedule**. Configuration changes invalidate the cache; OAuth or fetches
against an obsolete registry revision cannot commit. Every read checks the current
revision and 15-minute freshness requirement. Tool replay recalculates against current
snapshots rather than replaying stale availability or event-search receipts.

A complete refresh covers today through 90 days ahead and retains titles (up to 300
characters), times, status/transparency, the current user's attendance response and
calendar metadata. Descriptions/locations/links/other attendees are omitted. Shared
calendar-derived replies can persist in the conversation where requested, under that
conversation's visibility. No chat histories are copied across conversations.

The old per-user family/personal-ID selection remains supported only when no household
registry is configured. Its snapshot stays personal-chat only. Legacy busy-only or
14-day snapshots require a refresh before agenda/search features are enabled. A
household registry never falls back to these private caches. The Google primary alias
is not implicitly included in the household registry.

## Run and verify

Migration `007_household_calendar_registry.sql` is additive; apply it through
`python -m household.db` before running the new API/worker. Reuse this checkout's
established Compose project and database volume:

```sh
docker compose -p household-poc-dev --env-file apps/bridget/.env up --build -d
.venv/bin/python -m household.calendar_registry validate apps/bridget/calendars.toml
.venv/bin/python -m household.calendar_registry apply apps/bridget/calendars.toml
```

Open `/schedule` and refresh to populate the shared cache. No hosted deployment is
included. Do not change Compose project names, which would select another volume.

Use a disposable PostgreSQL database. Fixtures create/remove isolated schemas and use
synthetic identities/events and controlled signed OAuth endpoints; no paid inference
or real event writes are used by the automated tests:

```sh
TEST_DATABASE_URL='<disposable PostgreSQL URL>' .venv/bin/python -m pytest -q apps/bridget/tests
.venv/bin/ruff check apps/bridget
.venv/bin/ruff format --check apps/bridget
node --check apps/bridget/src/household/static/schedule.js
node apps/bridget/tests/schedule-browser.test.cjs
node apps/bridget/tests/browser.test.cjs
node apps/bridget/tests/grocery-browser.test.cjs
```

Coverage includes Family sharing, authenticated member routing, private-history/job
isolation, no private-cache fallback, disabled/use flags, idempotent config application,
cache invalidation, registry changes during OAuth/fetch, failed partial reads, CSRF,
OIDC signatures/state/nonce/audience/expiry/PKCE, pagination, conflicts, all-day/DST,
search sorting/horizons and safe registry metadata rendering.
