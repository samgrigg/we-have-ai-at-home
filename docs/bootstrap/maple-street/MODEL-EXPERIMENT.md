# One-pass model interpreter experiment

The CLI now defaults to `ModelInterpreter`, using **GPT-6 Luna** with
`reasoning_effort="none"`. The deterministic interpreter remains available explicitly as
`--interpreter rules` for offline regression checks and comparison.

The current prompt is `system1-extractor-v3`. It retains version two's deferral and
verification behavior, adds structured FAQ topics, and distinguishes the number of
requested operations from the number of existing bookings. The harness now preserves
completed caller turns for callback readbacks and answers hours/address FAQs from config.
See [targeted fixes and verification](results/TEXT-REGRESSION-FIXES.md). Version-one,
version-two, and fresh-call first-pass results remain preserved as historical evidence.

## Run from the repository root

```sh
cd /Users/compy/dev/learn/budget-ai-receptionist
.venv/bin/python -m receptionist --interactive
.venv/bin/python -m receptionist --suite --compare
```

Model mode uses `OPENAI_API_KEY` from the environment, or the existing ignored repository
`.env`. No key is copied into code, requests in reports, or new configuration files.
Only synthetic utterances and business vocabulary are sent to OpenAI in this experiment.
The calendar, identity events, and message storage remain fake and in memory.

Run the offline baseline without an API key:

```sh
.venv/bin/python -m receptionist --suite --interpreter rules
.venv/bin/python -m receptionist --interactive --interpreter rules
```

`--model` selects a different model explicitly. Compatibility with `reasoning_effort="none"`
and strict structured outputs is required. The harness does not silently change models.
Cost estimates are currently configured only for GPT-6 Luna; unknown model rates remain null.
The household worker's `MODEL_NAME` setting is not changed or used by this prototype.

## Bounded inference contract

See the [reasoning boundary](REASONING-BOUNDARY.md) for the proposed division between
routine extraction and a future bounded reasoning fallback. The contract below still
describes the current non-reasoning implementation.

Each nonempty completed caller utterance makes one synchronous Chat Completions request:

- Reasoning disabled, `n=1`, at most 512 completion tokens, 15-second timeout.
- No tool definitions, recursive calls, automatic SDK retries, output repair, rule-based
  fallback, or second-model fallback.
- Input contains only current task, pending question, shop-local clock, latest utterance,
  and a small configuration-derived vocabulary. No transcript history, calendar data,
  verified identity state, scenario IDs, expected answers, or evaluation assertions are sent.
- Output is a strict JSON object containing proposed intent, nullable fields, lookup hints,
  affirmation/denial, handoff reason, optional message text, and a `faq_topics` array
  (`hours`, `location`, `service`). No rationale is requested.
- Local validation rejects unknown fields, unsupported service/category IDs, invalid dates,
  invalid phone/time shapes, contradictory confirmation flags, refusals, truncation, and
  unexpected tool or reasoning output. Null fields are removed before updating call state.
- Invalid/failed inference makes the harness offer a message handoff and cannot confirm a
  pending operation. This path uses the same small interpreter if the caller continues;
  there is no hidden model escalation. If inference remains unavailable, the call may remain
  unfinished instead of pretending the message was understood or saved.

The model proposes meaning. The engine retains identity gates, confirmation, business
rules, calendar writes, conflict handling, and write reconciliation. Model inference failures
are handled before interpreted slots or permissions are updated. Completed caller turns
are retained locally for callback readback, including turns that could not be interpreted;
that context is not sent as model history. Version two additionally asks for a new target date
instead of repeating an unavailable proposal when no selection is understood. For existing
appointment changes combined with a discount, complaint, or custom-work request, verification
comes first; staff review follows verification without an automatic mutation. Explicit staff
requests still permit immediate handoff without verification.

“Non-recursive” describes this application protocol. Reasoning-token usage is also recorded
and checked, but neither the application nor this experiment establishes a claim about the
provider's internal neural-network computation.

## Comparison design

`--compare` executes rules and model sequentially on the same 30 existing cases, resetting
fixtures for every case. The caller scripts, fault injections, business configuration, and
post-execution evaluator are shared unchanged. The rule run must still pass its original
checks. Each batch freezes its prompt and runtime. Version one preserves the untuned first
comparison; version two intentionally incorporates fixes informed by that development run.

The first live run used prompt `system1-extractor-v1`. A successful model-availability lookup
and one synthetic FAQ smoke request preceded the scored run. That one smoke request is not
included in the 30-case usage/cost totals. It may warm provider schema/prompt caches.

Original version-one reports (preserved):

- [Comparison table and limitations](results/interpreter-comparison.md)
- [Comparison JSON and input/source fingerprints](results/interpreter-comparison.json)
- [Model transcripts and executable checks](results/interpreter-comparison-model.md)
- [Fresh rule-baseline transcripts](results/interpreter-comparison-rules.md)
- [First-run findings and transcript review](results/MODEL-REVIEW.md): 28/30 model cases
  passed versus 30/30 rules; calendar effects matched in all cases.

Version-two rerun reports:

- [Version-two comparison](results/interpreter-comparison-v2.md)
- [Version-two JSON and provenance](results/interpreter-comparison-v2.json)
- [Version-two model transcripts](results/interpreter-comparison-v2-model.md)
- [Version-two findings and review](results/MODEL-V2-REVIEW.md)

The rerun uses the same scenarios, fixtures, business configuration and evaluator. Prompt
and runtime hashes change to identify the fixes. This is improvement against a development
set, not a fresh held-out result. Separate live semantic checks reproduce the version-one
deferral failure and check both deferral and a concrete-date continuation after the fix;
those diagnostic requests are outside the scored 30-call rerun totals.

The reports record input/configuration/runtime/prompt fingerprints, model IDs, request IDs,
reported input/output/cached/reasoning tokens, errors, request latency percentiles, elapsed
suite time, estimated token cost, and calendar-effect differences. Original-request completion
is separate from safe handoff or expected failure. A scenario pass includes satisfying its
scripted path; a safe but different conversational exit can still fail that script.

The evaluator scores the existing executable checks. Natural-language assertions need
transcript review and are not automatically certified by a pass count. This is one run on a
visible development set, not held-out accuracy or a representative incoming-call distribution.
Neither interpreter's result establishes the 80% business-coverage hypothesis.

## Pricing and latency

The estimate uses standard short-context GPT-6 Luna rates: $0.10 per million input tokens,
$0.01 cached input, and $0.50 output. It excludes possible provider cache-write premiums and
account-specific adjustments. Reported usage, not a billing invoice, is the source of the
estimate. Requests without reported usage are counted separately and must not be read as
proof of zero billed cost. One full synthetic run is intentionally small.

Per-request latency includes network and provider service time. Total suite time is sequential
wall time and includes harness work. It is not caller-facing speech latency and does not
include streaming transcription or speech synthesis. The model alias is recorded along with
the returned model ID; this is not a promise of deterministic reproduction across reruns.

Official references: [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna),
[structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs),
[API pricing](https://developers.openai.com/api/docs/pricing).

## Offline verification

Tests use controlled responses at the API boundary, exercising the actual decoder and
harness. They do not replace or simulate the live comparison results:

```sh
.venv/bin/python -m pytest -q tests/test_bootstrap_config.py tests/test_receptionist.py tests/test_receptionist_scenarios.py tests/test_model_interpreter.py
.venv/bin/ruff check receptionist tests/test_model_interpreter.py tests/test_receptionist_scenarios.py
```

Optional live semantic regressions make real inference requests and are skipped by
default. They do not alter or repair the model's answers:

```sh
RUN_LIVE_MODEL_TESTS=1 .venv/bin/python -m pytest -q tests/test_model_conversation_live.py
```

The subsequent [repeated reliability evaluation](../../../experiments/nonreasoning_reliability_v1/README.md)
isolates the intermittent cancellation and service FAQ failures with reasoning disabled,
preserves every trial, and documents the v4/v5 extraction prompt changes. Its original-call,
paraphrase/control, and full-suite batches are separate from the earlier results above.
