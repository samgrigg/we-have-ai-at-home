# Text Receptionist Implementation Plan

> **For agentic workers:** Execute inline with failing tests before implementation.

**Goal:** Run the 30 Maple Street development calls through a reusable text receptionist
and an in-memory calendar, recording transcripts, side effects, failures, and limitations.

**Architecture:** A replaceable one-pass interpreter proposes fields. A stateful engine
enforces validated business configuration, confirmation, ownership, and scheduling policy.
A separate simulation driver supplies caller turns and trusted events; an evaluator sees
expected outcomes only after execution. The runtime never receives scenario IDs or answers.

**Tech Stack:** Python 3.12+, standard library, existing jsonschema and pytest.

**Spec:** `docs/bootstrap/maple-street/README.md`, `VALIDATION.md`, `business.json`,
`fixtures.json`, and `calls.json` are the approved prototype contract.

## Global constraints

- Synthetic data and fake backend only; no credentials, paid inference, or external writes.
- Initial interpreter is a deterministic baseline, not an evaluated learned model.
- One interpretation pass per completed utterance; no recursive model calls.
- Explicit confirmation, trusted verification, cleanup occupancy, operation reconciliation,
  and preservation of the original on failed rescheduling remain mandatory.
- Do not change the original 30 caller scenarios to improve results.
- Report unmet or manually reviewed assertions honestly. Development pass rate is not
  real-world coverage. Keep original-intent completion separate from safe handoff.
- Keep the existing household application untouched. The repository-local `receptionist`
  package runs from the checkout and is not part of the household wheel.

## Task 1: Calendar and policy boundary

Files: `receptionist/calendar.py`, `receptionist/policy.py`, `tests/test_receptionist.py`.
Interface: `FakeCalendar(fixtures)`, `available(start, end, exclude_id=None)`, `lookup(owner)`,
`create(proposal, operation_id)`, `reschedule(id, proposal, revision, operation_id)`,
`cancel(id, revision, operation_id)`, `reconcile(operation_id)`; calendar operations return
copied appointment dictionaries. `SchedulingPolicy(config, now)` derives proposal intervals.

- [x] Write failing buffer-conflict, duplicate-operation, stale-revision, and failed-reschedule tests.
- [x] Run `.venv/bin/python -m pytest -q tests/test_receptionist.py` and observe missing behavior.
- [x] Implement in-memory atomic conflict checks, revision checks, receipts and policy validation.
- [x] Run the same tests and resolve failures.

## Task 2: Interpreter and stateful workflows

Files: `receptionist/interpret.py`, `receptionist/engine.py`, `receptionist/messages.py`.
Interface: `Receptionist(config, calendar, messages, now)`, `receive(text, final=True)`,
`verify(customer_id)`, `reject_code()`; replies expose `kind`, `text`, and factual metadata.
Structured trusted events are delivered through separate APIs, not parsed from caller text.

- [x] Add failing tests for no write before confirmation, material corrections, identity
  protection, partial utterances, and configuration-derived prices.
- [x] Implement one-pass interpretation, slot collection, bounded repair, authorized lookup,
  readbacks, action execution, FAQ answers, and confirmed message-taking.
- [x] Run the tests; add focused regressions before repairing newly discovered defects.

## Task 3: Independent simulation and evaluation

Files: `receptionist/simulation.py`, `receptionist/evaluate.py`, `receptionist/__main__.py`,
`tests/test_receptionist_scenarios.py`, and a generated report under
`docs/bootstrap/maple-street/results/`.
Interface: `run_case(config, fixtures, case)` returns transcript, effects and final state;
`evaluate_case(case, execution)` compares independently supplied expectations afterward.

- [x] Parameterize failing tests over all 30 original calls.
- [x] Implement conditional caller-step gates and bounded auto-responses for fixture name,
  callback and routine condition only. Never auto-confirm or supply expected appointment choices.
- [x] Implement failure injection at backend boundaries, not scenario-specific runtime branches.
- [x] Check expected calendar/message effects, ownership, unchanged records, confirmations,
  side-effect ordering, and per-scenario assertions. List prose-only claims needing review.
- [x] Run the suite, inspect failure transcripts, fix behavior without weakening expectations.
- [x] Add an interactive CLI and JSON/Markdown report output. Run CLI smoke checks and lint.
- [x] Update documentation and publish actual results and scope limitations.

No commit, deployment, or network integration is needed to make this prototype reviewable.

## Execution result

Completed inline. The original 30 scenarios pass executable checks; 11 complete the original
request, with the remaining cases exercising declines, handoffs and failure handling.
The configuration/runtime/scenario tests pass (138 total), along with lint and formatting.
Transcripts and JSON results are saved under `docs/bootstrap/maple-street/results/`.
No learned model, Google connection, real verification, or external write was used.
