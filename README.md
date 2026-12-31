# Bridget and B2B agent monorepo

Two applications share this repository and a uv workspace lockfile:

| App | Source | Python package | Local service |
| --- | --- | --- | --- |
| [Bridget](apps/bridget/README.md) | `apps/bridget/src/household` | `household` | Family/home assistant API on 8001, worker and PostgreSQL |
| [B2B agent](apps/b2b-agent/README.md) | `apps/b2b-agent/src/receptionist` | `receptionist` | Receptionist text harness and fake-calendar phone POC on 8002 |

Each app owns its dependencies, tests, environment example and Dockerfile. No shared
runtime package is introduced until there is code both apps actually need.

Current family scheduling work is in **Bridget**: the private read-only
[calendar registry](docs/bridget-calendar-registry.md) and
[scheduling harness](docs/bridget-scheduling.md). The B2B receptionist
remains a separate app.

## Development

Run from the repository root:

```sh
uv sync --frozen --all-packages
```

Use `uv run --all-packages` during combined development, or use `.venv/bin/python`
after syncing. To install one app alone, use `uv sync --frozen --package bridget` or
`uv sync --frozen --package b2b-agent`. These are real workspace packages; their Python
module names and existing `python -m` commands remain unchanged.

Copy the appropriate app's `.env.example` to its ignored `.env` for a new setup.
App-local values override the legacy root `.env`; process environment variables win.
Existing local app settings have been migrated without deleting the root environment.
Credentials, private webhook URLs and real call traces are never committed.

```sh
# Bridget's existing database/API/worker stack; keep its configured project name/volumes.
docker compose --env-file apps/bridget/.env up --build -d

# B2B text demo, without model requests.
uv run --all-packages b2b-receptionist --suite --interpreter rules --report /tmp/b2b-offline

# B2B phone server; requires its app-local Twilio/model settings.
uv run --all-packages uvicorn receptionist.phone:create_app --factory \
  --host 127.0.0.1 --port 8002 --workers 1 --no-access-log
```

The B2B phone setup, private trial authentication and fake-calendar limits are described
in [PHONE-POC.md](docs/bootstrap/maple-street/PHONE-POC.md). Its private logs remain under
root `.local/receptionist-phone`; no real calendar writes, staff transfers or email delivery
are integrated yet. Bridget retains its existing Google sign-in and family data boundaries.

## Tests

```sh
.venv/bin/python -m pytest -q tests apps/b2b-agent/tests
TEST_DATABASE_URL='<disposable PostgreSQL URL>' .venv/bin/python -m pytest -q apps/bridget/tests
node apps/bridget/tests/browser.test.cjs
node apps/bridget/tests/grocery-browser.test.cjs
.venv/bin/ruff check apps tests scripts
```

Bridget's tests create and clean up isolated schemas on the supplied test database.
Live model tests are skipped unless `RUN_LIVE_MODEL_TESTS=1` is set; they make billable
requests. App README files contain additional runtime and test instructions.

## Builds and deployment

Build from the repository root:

```sh
docker build -f apps/bridget/Dockerfile -t bridget .
docker build -f apps/b2b-agent/Dockerfile -t b2b-agent .
```

Root `compose.yaml` and `render.yaml` continue to describe the existing Bridget stack,
with unchanged service names, ports and database volume. Their build paths select the
Bridget Dockerfile. Root `Dockerfile` is a compatibility link to that same file. No Render
configuration is applied by this migration; automatic deployment remains disabled.

## Preserved history

The working receptionist POC was committed and pushed as `e2af203` before restructuring.
Historical specifications, business bootstrap fixtures and evaluation artifacts stay
under root `docs` and `experiments`, preserving their recorded paths and saved bytes.
Current rerun drivers understand the moved runtime; the original sealed evaluator is
unchanged and retains its original source/version checks. `scripts/validate_bootstrap.py`
and `.env.phone.example` remain compatibility entry points.
