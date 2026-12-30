# Bridget and B2B agent monorepo

Keep the pushed POC checkpoint `e2af203` recoverable. Use `apps/bridget` for the existing
`household` package and `apps/b2b-agent` for `receptionist`. Preserve Python package names
and application behavior. Each app owns its manifest, tests, Dockerfile, README and
environment example. A virtual uv workspace shares one reproducible lockfile and dev tools.

Keep `docs/bootstrap`, sealed evaluator inputs and historical result artifacts in place
and byte-for-byte intact. Move the bootstrap validator implementation into the B2B package
and retain the root script as a compatibility entry point. Adapt mutable rerun drivers to
fingerprint the installed runtime and relocated tests. Keep private call logs at their
existing ignored root path. Scope local environments to app files, with a root fallback
for existing setup; never commit credentials or real call logs.

Keep existing Bridget service names, database volume, ports and Render deployment settings.
Build Docker images from the repository root with app-specific Dockerfiles. Root Compose
and Render configuration remain compatibility entry points for the existing Bridget stack.
Do not deploy or restart that stack during migration. Restart only the locally managed
receptionist after installing the workspace. Push the tested migration on the current
feature branch, without merging main or rewriting history.
