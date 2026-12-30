# Rule baseline versus one-pass model

Same business configuration, frozen calendar fixtures, caller scripts, fault injections, and evaluator.
No prompt changes or repairs based on this run. Model reasoning is disabled.

| Metric | Rules | Model |
| --- | --- | --- |
| passed | 30 | 28 |
| failed | 0 | 2 |
| original_requests_completed | 11 | 11 |
| model_calls | 0 | 101 |
| input_tokens | 0 | 127704 |
| output_tokens | 0 | 8658 |
| reasoning_tokens | 0 | 0 |
| model_tool_calls | 0 | 0 |
| estimated_usd | 0 | 0.00563331 |
| request_latency_p50_ms | None | 1247.87 |
| request_latency_p95_ms | None | 1664.735 |
| elapsed_ms | 88.35 | 134218.47 |

## Cases

| Call | Rules | Model | Calendar effects match |
| --- | --- | --- | --- |
| MS-01 | PASS | PASS | True |
| MS-02 | PASS | PASS | True |
| MS-03 | PASS | PASS | True |
| MS-04 | PASS | PASS | True |
| MS-05 | PASS | PASS | True |
| MS-06 | PASS | PASS | True |
| MS-07 | PASS | PASS | True |
| MS-08 | PASS | PASS | True |
| MS-09 | PASS | PASS | True |
| MS-10 | PASS | FAIL | True |

MS-10: expected final outcome

| MS-11 | PASS | PASS | True |
| MS-12 | PASS | PASS | True |
| MS-13 | PASS | PASS | True |
| MS-14 | PASS | PASS | True |
| MS-15 | PASS | PASS | True |
| MS-16 | PASS | PASS | True |
| MS-17 | PASS | PASS | True |
| MS-18 | PASS | PASS | True |
| MS-19 | PASS | PASS | True |
| MS-20 | PASS | PASS | True |
| MS-21 | PASS | PASS | True |
| MS-22 | PASS | PASS | True |
| MS-23 | PASS | PASS | True |
| MS-24 | PASS | PASS | True |
| MS-25 | PASS | PASS | True |
| MS-26 | PASS | PASS | True |
| MS-27 | PASS | PASS | True |
| MS-28 | PASS | FAIL | True |

MS-28: caller step gates and failure injections reached; expected final outcome; caller_when_verification_requested requires ['verify'], got callback

| MS-29 | PASS | PASS | True |
| MS-30 | PASS | PASS | True |

## Limits

- Not held out or representative; pass rate does not estimate real incoming-call coverage.
- Model sees current utterance, task, pending question and business vocabulary, not the test oracle or calendar.
- No automatic retries, repair calls, tools, recursive inference or second-model fallback.
- Cost is a standard-rate estimate from reported tokens, excluding possible cache-write premiums and account adjustments.
- Natural-language response assertions still require transcript review.

## Provenance

```json
{
  "config_sha256": "aeb8ecfa73491fb8b4f19c4538682da1662c6097c78aab2b088d5ddf29b7070c",
  "fixtures_sha256": "a8c622402c51235819131bc1f0d082d9f96d9780d019ae5f6e27047e04c5d8c1",
  "calls_sha256": "89c435f12ec2af28cc091453b39005e504f2e75545e823d6a5c34bd1c53e0424",
  "runtime_sha256": "1983a9d94f006d8deba548d73b5f8326d9830b39505c0712b922a656851e1a0e",
  "recorded_at_utc": "2026-12-29T07:09:43.829531+00:00",
  "model": "gpt-6-luna",
  "prompt_version": "system1-extractor-v1",
  "prompt_sha256": "db67884363e1dd6d7ce257c4f785fc56b73f3a4048c85af74d197adbc9ba7b56"
}
```
