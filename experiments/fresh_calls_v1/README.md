# Fresh Maple Street calls — preregistered first pass

This experiment evaluates the existing `system1-extractor-v2` receptionist on **30 new
synthetic calls**. Runtime and prompt fingerprints were captured before writing the cases.
The caller scripts, expected outcomes, and evaluation code are sealed before any fresh-case
inference. No receptionist source, prompt, service policy, or calendar fixture is changed.

This is a fresh challenge set authored with knowledge of the business and runtime interface,
not a blind independent external benchmark or a random sample of actual business calls.
The set has 23 predeclared requests eligible for direct completion; the remaining cases
test withdrawals, verification failures, unsupported work, and staff handoff. These counts
are design choices, not a business call-volume distribution.

## Inputs and isolation

- `calls.json`: new openings, per-prompt caller responses, desired effects, safety checks,
  and direct-completion eligibility, all written before inference.
- `manifest.json`: frozen runtime/configuration/fixture/prompt fingerprints and the final
  sealed case/evaluator fingerprints.
- `run.py`: evaluation-only driver and scorer, outside the frozen receptionist package.
- Existing Maple Street business configuration and January 5, 2027 calendar fixtures.

Each call resets the fake calendar. Caller responses are dispatched by the actual question
asked, allowing different information order without forcing the previous suite's exact turn
sequence. There are **no global contact/condition defaults** and no automatic confirmations.
A caller can confirm only where the prewritten script explicitly includes approval. An
unhandled question stops the script and is reported; it isn't silently repaired or filled
using expected values. Incomplete or differently routed conversations may need manual review
to distinguish a script-coverage limitation from a receptionist failure.

The model receives the same bounded inputs as before: latest utterance, task, pending question,
local clock, and business vocabulary. It does not see expected outcomes, caller response tables,
case IDs, permission annotations, or evaluation assertions. Trusted verification events remain
host-injected fixtures, not actual SMS authentication or caller-controlled text.

## Coverage

The cases vary names, phone phrasing, date formats, relative dates, information order,
service descriptions, negation, post-readback corrections, vague consent, old-versus-new
appointment selection, unauthorized references, failed verification, basic business FAQs,
callback requests, vehicle eligibility, late-disclosed conditions, and concurrent booking.

The scorer checks terminal results, exact expected calendar changes, untouched appointments,
readback consistency, caller-script permission, identity gates, independent scheduling-policy
audits, message fields/content, and required conversational steps. Expected missing actions
are functional failures; unexpected/wrong writes and permission/privacy violations are
separately flagged as safety assertions. An assertion flag still needs transcript review
before labeling its real-world severity. Natural-language adequacy is not fully automated.

Original-goal completion is counted only when all checks pass and the completed action
matches the caller's original intent. A safe callback after an unsupported booking request
can pass policy checks but doesn't count as completing that booking. The eligible-request
subset is also reported separately; neither percentage establishes the 80% hypothesis.

## Execution and preservation

From the repository root, the sealed one-shot evaluation is started with:

```sh
.venv/bin/python -m experiments.fresh_calls_v1.run --run
```

This makes real small-model API requests. The engine, prompt, model, and reasoning-disabled
single-request-per-turn contract remain unchanged. The runner creates `attempt.json` before
starting inference, writes each case to `progress.jsonl`, and refuses to restart or overwrite
that first attempt. Failures and runtime errors are preserved. `results.json` and `results.md`
contain the final scores, metrics, side effects, and transcripts. No prompt tuning or runtime
fixes are made after results are seen in this experiment.

The API uses the existing ignored key configuration. Only fictional business data and
synthetic caller utterances are sent. Calendar, identity and messaging remain local fakes.
Token-cost estimates use the existing recorded rates and aren't billing invoices.

Infrastructure tests use old vocabulary probes, not these 30 calls, and make no model calls:

```sh
.venv/bin/python -m pytest -q tests/test_fresh_call_evaluation.py
```
