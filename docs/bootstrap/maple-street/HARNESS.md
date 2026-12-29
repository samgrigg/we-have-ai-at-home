# Text receptionist prototype

The repository-local `receptionist` package runs the validated Maple Street configuration
against a fake calendar. It has no Google connection, real SMS, model API calls, or durable
storage. It is separate from the existing household application and is not included in
that application's wheel or deployed services.

## Run it

Use the existing development environment; install locked dependencies if needed:

```sh
uv sync --frozen --default-index https://pypi.org/simple
.venv/bin/python -m receptionist --suite
.venv/bin/python -m receptionist --interactive
```

The suite writes [readable transcripts and checks](results/text-harness.md) and a
[JSON execution report](results/text-harness.json). Every case starts with fresh fixture
data and the frozen clock **January 5, 2027, 8 a.m. America/Chicago**. The JSON case file is
a specification, not a result file; its caller scenarios have not been rewritten to pass.

For one case or an alternative output path:

```sh
.venv/bin/python -m receptionist --suite --case MS-23 --report /tmp/maple-ms23
```

An interactive example:

```text
Exterior for my sedan, routine dirt, January 8 at 1 p.m.
Casey Park
202-555-0105
Yes, book it.
```

Answer only when the receptionist asks; there is no automatic caller in interactive mode.
`/quit` exits. Each launch is a new call with a fresh in-memory calendar; nothing survives
process exit. For rescheduling/cancellation demonstrations, explicitly enable host-only
synthetic identity events:

```sh
.venv/bin/python -m receptionist --interactive --test-events
```

After requesting a cancellation/change and receiving a verification prompt, the host can
enter `/verify C001` (Alex's fixture identity) or `/reject`. These commands simulate trusted
integration events. They are not authentication, and no real codes are sent or checked.
Ordinary caller text containing `identity.verified` has no verification authority.

## Components and boundaries

| File | Responsibility |
| --- | --- |
| `receptionist/interpret.py` | One-pass, deterministic intent/field interpretation. A replaceable baseline, not a learned model. |
| `receptionist/engine.py` | Conversation state, missing-field questions, identity gates, readbacks, confirmation, FAQ prices, handoff, and action execution. |
| `receptionist/policy.py` | Configuration-derived durations, prices, hours/overrides, start grid, lead time, horizon, and alternative-slot search. |
| `receptionist/calendar.py` | Scheduling protocol and serialized in-memory appointments, buffers, revisions, operation receipts, and reconciliation. |
| `receptionist/messages.py` | In-memory confirmed messages and staff tasks. No external delivery or task worker. |
| `receptionist/simulation.py` | Synthetic caller driver and fault-injecting adapters. Runtime receives inputs, not expected answers. |
| `receptionist/evaluate.py` | Post-execution outcome/effect checks and independent alternative-slot auditing. |
| `receptionist/__main__.py` | Interactive CLI and suite report generation. |

The engine validates configuration and adapter capability declarations before a call.
Although the configuration names Google Calendar as its intended backend, this CLI always
injects the fake adapter; it never interprets that setting as authorization to connect to
Google. A real adapter is still future work and must not claim the fake's atomic in-memory
rescheduling guarantees without implementing them.

An interpreter implements `interpret(text, *, task, pending, now)` and returns an
`Interpretation` containing proposed intent, fields, lookup hints, affirmation/denial, and
handoff reason. It cannot call tools or verify a caller. The engine invokes it once per
nonempty completed utterance; partial transcripts cannot change state or execute actions.
Replacing this baseline with a learned model requires validating that model's output and
re-evaluating the harness with fresh calls. No learned-model conclusion follows from this run.

## What the 30 calls demonstrate

The executable evaluation checks requested outcomes and calendar/message effects, including:

- Configured prices and durations, cleanup occupancy and scheduling boundaries.
- No write before confirmation, renewed readback after corrections, and no partial writes
  for multi-vehicle requests.
- Trusted verification before appointment disclosure/change, exact booking selection,
  and unchanged unrelated appointments.
- Race rejection, write reconciliation without duplicate creation, unconfirmed outcomes,
  calendar outages, failed reschedules, and failed message storage.
- Valid offered alternatives, bounded clarification and code failures, and callback behavior.

The driver supplies only the scripted caller messages, explicit trusted events, and fixture
defaults for missing name, callback, and routine-condition answers. It never supplies an
expected service, date, action, or confirmation. Conditional script steps require the actual
runtime to reach the appropriate question/readback first. Failure injections operate at
calendar/message-store boundaries. Runtime code has no scenario IDs or expected outcomes.

Reports score executable checks. The original natural-language `must` / `must_not` statements
are also printed beside each transcript for review, but are not all independently scored as
free-form language assertions. [Transcript review notes](results/TRANSCRIPT-REVIEW.md) record
the review of this baseline run separately. A safe handoff is a policy success, not completion
of the caller's original booking request.

## Limits and next experiment

- The interpreter uses visible vocabulary and constrained date/time patterns. Abbreviated
  dates, elaborate negation, unsupported paraphrases, multiple requests, and arbitrary caller
  language are not established as reliable. This is a harness baseline, not an 80% claim.
- The visible suite is intentionally heavy on boundary/failure cases. Its 11 original
  request completions out of 30 do not estimate a business's actual completion rate.
- Slot suggestions currently search for the earliest eligible slots, not the nearest dates
  to a caller's preference. FAQ support currently focuses on service prices and inclusions.
- Existing customers are fixture identities. New bookings have a synthetic owner placeholder;
  customer enrollment and a production identity-provider binding are not implemented.
- Messages and staff tasks are lists in memory. A real inbox, retry worker, persistent operation
  receipts, and recovery after process restart remain future work.
- Google integration, telephony, speech, learned-model interpretation, generative fallback,
  and onboarding compilation are not part of this increment.

The next useful experiment is plugging a one-pass learned interpreter into the same harness,
then evaluating fresh paraphrases and independently authored calls. Keep this visible suite
for regression checks and use a separate representative, held-out set for the 80% hypothesis.

## Verification

No database, network credentials, or paid inference is needed:

```sh
.venv/bin/python -m pytest -q tests/test_bootstrap_config.py tests/test_receptionist.py tests/test_receptionist_scenarios.py
.venv/bin/ruff check receptionist scripts/validate_bootstrap.py tests/test_bootstrap_config.py tests/test_receptionist.py tests/test_receptionist_scenarios.py
.venv/bin/python -m receptionist --suite
```
