# Same-model reasoning comparison: FRESH-18 and FRESH-21

Both previously failing calls passed in both arms of this comparison. The model
was `gpt-6-luna` throughout, with the unchanged v3 prompt, schema, fixture clock,
business configuration, caller scripts, and application runtime. The assigned
`reasoning_effort` was the only request setting changed between matched arms.

One full call was run per case/setting, in the predeclared order: FRESH-18 none,
FRESH-18 low, FRESH-21 low, FRESH-21 none. No tuning or retries occurred.

| Case | None | Low | Reported reasoning tokens, none / low |
| --- | --- | --- | ---: |
| FRESH-18: cancel full detail, preserve exterior | PASS | PASS | 0 / 207 |
| FRESH-21: full-detail/minivan price and duration | PASS | PASS | 0 / 124 |

In both FRESH-18 arms the harness verified the synthetic identity, read back the
full-detail cancellation, cancelled B003 after explicit confirmation, and kept
the exterior appointment intact. In both FRESH-21 arms it quoted **$220 and 240
minutes**, derived from configuration, without unnecessary clarification.

## Cost and latency

| Case | None cost estimate | Low cost estimate | None inference time | Low inference time |
| --- | ---: | ---: | ---: | ---: |
| FRESH-18, two model requests | $0.00012728 | $0.00038384 | 4.242 s | 4.186 s |
| FRESH-21, one model request | $0.00006065 | $0.00013204 | 1.033 s | 2.199 s |
| Total | $0.00018793 | $0.00051588 | 5.275 s | 6.385 s |

Reasoning was active: the API reported nonzero reasoning tokens in the low arm.
Those counts are part of completion usage, not a separately added output-token
charge. No internal reasoning text was requested or retained.

Costs are standard-rate estimates from reported token usage, not invoices, and
exclude possible cache-write premiums/account adjustments. Cache hits differed
between arms, including an uncached first low request, so the observed roughly
2.7x aggregate cost ratio does not isolate reasoning-token overhead. Timing is
summed inference time, not speech latency, and these few samples do not establish
a latency difference.

## Controls and scoring

- Both arms retained the same 512-token completion limit and 15-second timeout.
  All six model requests finished normally; no truncation or API failure occurred.
- The comparison interpreter is isolated in this experiment. An offline control
  verified its none request equals the production interpreter's request, and its
  low request differs only in effort. Production remains non-reasoning.
- Saved request payloads matched across both arms at every corresponding model
  turn for each case, not only at the opening. Verified in [audit.json](results-v1/audit.json).
- The original scorer explicitly forbids any reasoning tokens. Its raw result is
  retained, including that expected contract failure in the low arm. Experiment
  business scores replace only the combined zero-reasoning/no-tools check with
  separate no-tools and assigned-effort checks. Functional, identity, confirmation,
  correct-target, and unrelated-booking checks remain unchanged. No such checks failed.
- Original first-pass and full-rerun artifacts and all production source hashes
  were checked unchanged. Exact public structured outputs, request snapshots,
  response IDs, resolved models, finish reasons, usage, and timings are preserved.

Reasoning support was checked against the [official model documentation](https://developers.openai.com/api/docs/models/gpt-6-luna).

## Interpretation

This establishes that both calls **can succeed without reasoning** under the
current prompt and inputs. Their earlier failures were not reproduced in this
small comparison. It does not establish that either setting handles them reliably,
that reasoning prevents the observed errors, or that these cases never benefit
from reasoning. There is no success-rate improvement to attribute to reasoning
in these four trials. Repeated matched trials would be needed to estimate that.

Keep FRESH-21 in the intended direct-extraction scope. Keep contrastive FRESH-18
as a candidate for testing a reasoning fallback, without declaring reasoning
necessary. Do not enable routing based on this experiment alone.

## Artifacts and verification

- [Comparison and transcripts](results-v1/results.md)
- [Detailed results and exact request snapshots](results-v1/results.json)
- [Manifest, predeclared plan, and source hashes](results-v1/manifest.json)
- [Per-call journal](results-v1/progress.jsonl)
- [Original failed full-rerun cases](../fresh_calls_v1/reruns/post-fixes-v3/FINDINGS.md)

Offline controls: **28 passed**, covering the existing model boundary, original
fresh-call driver/scorer, and three new experiment controls. Ruff passed.

The experiment's `run.py --check` validates inputs without inference or writes;
`run.py --run` performs billable inference only when its output directory does
not already exist. Existing results cannot be overwritten or retried in place.
