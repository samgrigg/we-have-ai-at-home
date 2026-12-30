# B2B agent

The current B2B agent is a bounded receptionist for the synthetic Maple Street detailing
business. Its Python package remains `receptionist`. The text engine, strict non-reasoning
interpreter and Twilio phone adapter share the same scheduling and confirmation rules.

Run these commands from the repository root:

```sh
uv sync --frozen --all-packages
uv run --all-packages b2b-validate
uv run --all-packages b2b-receptionist --suite --interpreter rules --report /tmp/b2b-offline
uv run --all-packages b2b-receptionist --interactive
uv run --all-packages uvicorn receptionist.phone:create_app --factory \
  --host 127.0.0.1 --port 8002 --workers 1 --no-access-log
```

Use `apps/b2b-agent/.env`, based on [.env.example](.env.example), for model/Twilio settings.
The legacy root `.env` remains a fallback; app-local values override it and exported
environment variables override both. Existing local settings were copied without changing
the root file. Private logs remain at root `.local/receptionist-phone`, including when
`PHONE_LOG_DIR` is relative or commands are launched outside the checkout directory.

See [phone setup](../../docs/bootstrap/maple-street/PHONE-POC.md),
[Alpha 1 punch list](../../docs/receptionist-alpha-1.md),
[text harness](../../docs/bootstrap/maple-street/HARNESS.md),
[pricing](../../docs/receptionist-pricing.md), and
[onboarding](../../docs/receptionist-onboarding.md).

The fake calendar/configuration and historical experiment artifacts remain at the root
under `docs/bootstrap` and `experiments`. The root validator script is a compatibility
entry point. New evaluation fingerprints record the installed app source. Existing sealed
inputs/results have not been rewritten. The POC is not a real calendar or message service.

```sh
.venv/bin/python -m pytest -q apps/b2b-agent/tests
RUN_LIVE_MODEL_TESTS=1 .venv/bin/python -m pytest -q apps/b2b-agent/tests/test_phone_model_live.py
docker build -f apps/b2b-agent/Dockerfile -t b2b-agent .
```

Live tests make billable model requests. A production-style install can select just this
app with `uv sync --frozen --no-dev --package b2b-agent`; development uses `--all-packages`
so running one app does not remove the other's dependencies from the shared environment.
The Docker build uses the repository root as context, including the preserved bootstrap
fixtures, and starts only the fake-calendar phone POC when configured.
