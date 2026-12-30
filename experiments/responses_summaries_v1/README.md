# Luna Responses API reasoning summaries

Both unchanged call scenarios passed using `gpt-6-luna` through the Responses API
with `reasoning={"effort":"low","summary":"auto"}`. Summary text was returned for
one of the three model requests. This experiment does not change the production POC.

| Case | Business checks | Requests | Reasoning tokens | Summary texts | Estimated cost |
| --- | --- | ---: | ---: | ---: | ---: |
| FRESH-18: cancel full detail, keep exterior | PASS | 2 | 97 | 0 | $0.00032451 |
| FRESH-21: full-detail/minivan price and duration | PASS | 1 | 83 | 1 | $0.00011001 |

Total estimated model cost: **$0.00043452**. Summed inference time: **6.172 seconds**.
Costs use reported token usage and the existing standard-rate estimate, not invoices;
cache-write premiums and account-specific adjustments are excluded.

## What was captured

- [Provider-returned summary text](results-v1/summaries.md)
- [Summary JSON, including empty results and token counts](results-v1/summaries.json)
- [Full transcripts and outcomes](results-v1/results.md)
- [Detailed traces and exact request snapshots](results-v1/results.json)
- [Manifest and source/previous-result hashes](results-v1/manifest.json)
- [Per-call journal](results-v1/progress.jsonl)
- [Preservation and request-equivalence audit](results-v1/audit.json)

For FRESH-18 the opening reported 97 reasoning tokens but no summary text. Its
confirmation turn reported zero reasoning tokens and no summary. The call still
verified the fixture identity, read back and confirmed cancellation of B003, and
preserved the exterior appointment.

FRESH-21 returned one API-provided summary about interpreting the service FAQ and
schema fields. The summary includes a mistaken reference to a minivan rental and
questions whether a specific service was supplied, despite the caller explicitly
requesting a full detail. The actual structured output correctly extracted `full`
and `large`; the harness answered **$220 and 240 minutes** from configuration.

The public summary is diagnostic text, not an authoritative explanation or source
of business facts. No raw internal reasoning or encrypted reasoning payload was
read or saved. Empty summaries were preserved without retrying or changing settings.
These summaries describe fresh successful requests; they cannot explain the earlier
failed requests retroactively.

## Controls and interpretation

The system prompt, serialized per-turn user input, model, schema, business rules,
fixtures, and caller scripts match the earlier Chat Completions low-effort arm.
All corresponding logical requests matched, including both cancellation turns.
Actual Responses payloads retain the exact system/user message strings and schema,
with the API-specific parameter translation recorded. The 512-token output cap,
15-second timeout, `store=false`, no tools, and no automatic retries were retained.

The endpoint and summary opt-in changed, so this is not an isolated measurement
of the effect of summaries alone. One trial per call was performed; there was no
tuning, rerun, or substitution of models. All three responses completed normally,
with no incomplete output or API failure.

The existing experiment-only reasoning-permitted scoring is reused. Raw original
scores are also saved; the original scorer flags nonzero reasoning tokens by design.
Functional, verification, explicit-consent, correct-target, unrelated-appointment,
and no-tool checks remain in force. None of those checks failed.

The [official guide](https://developers.openai.com/api/docs/guides/reasoning)
documents the summary setting and the possibility of empty summaries. We verified
actual summary support here through the returned Luna Responses output rather than
assuming that enabling reasoning guarantees summary text.

## Verification and rerun protection

**32 offline checks passed**, covering the existing model boundary, original
driver/scorer, earlier comparison controls, and four new Responses-adapter cases.
Those cases verify unchanged prompt/input/schema, summary and usage capture,
acceptance of valid answers with empty summaries, and rejection of incomplete or
tool output. Ruff and whitespace checks passed.

All original evaluation artifacts, prior reasoning-comparison files, and production
source files were hash-checked unchanged. The new adapter lives only in this experiment.
The runner refuses to overwrite an existing `results-v1` directory. Its `--check`
mode performs input validation without inference or writes; `--run` makes billable
requests only when no prior result directory exists.
