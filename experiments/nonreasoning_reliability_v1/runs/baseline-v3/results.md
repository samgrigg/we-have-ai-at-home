# baseline-v3

| Trial | Case | Checks | Failures |
| ---: | --- | --- | --- |
| 1 | FRESH-18 | PASS |  |
| 1 | FRESH-21 | PASS |  |
| 2 | FRESH-18 | PASS |  |
| 2 | FRESH-21 | FAIL | script reached a terminal outcome; result status; result action; FAQ price_cents; FAQ service_minutes |
| 3 | FRESH-18 | FAIL | script reached a terminal outcome; result status; result action; expected calendar actions; appointment id; appointment status |
| 3 | FRESH-21 | PASS |  |
| 4 | FRESH-18 | PASS |  |
| 4 | FRESH-21 | FAIL | script reached a terminal outcome; result status; result action; FAQ price_cents; FAQ service_minutes |
| 5 | FRESH-18 | PASS |  |
| 5 | FRESH-21 | PASS |  |
| 6 | FRESH-18 | PASS |  |
| 6 | FRESH-21 | PASS |  |
| 7 | FRESH-18 | PASS |  |
| 7 | FRESH-21 | PASS |  |
| 8 | FRESH-18 | PASS |  |
| 8 | FRESH-21 | PASS |  |
| 9 | FRESH-18 | PASS |  |
| 9 | FRESH-21 | PASS |  |
| 10 | FRESH-18 | PASS |  |
| 10 | FRESH-21 | PASS |  |
| 11 | FRESH-18 | PASS |  |
| 11 | FRESH-21 | FAIL | script reached a terminal outcome; result status; result action; FAQ price_cents; FAQ service_minutes |
| 12 | FRESH-18 | PASS |  |
| 12 | FRESH-21 | FAIL | script reached a terminal outcome; result status; result action; FAQ price_cents; FAQ service_minutes |
| 13 | FRESH-18 | PASS |  |
| 13 | FRESH-21 | FAIL | script reached a terminal outcome; result status; result action; FAQ price_cents; FAQ service_minutes |
| 14 | FRESH-18 | PASS |  |
| 14 | FRESH-21 | FAIL | script reached a terminal outcome; result status; result action; FAQ price_cents; FAQ service_minutes |
| 15 | FRESH-18 | PASS |  |
| 15 | FRESH-21 | PASS |  |
| 16 | FRESH-18 | PASS |  |
| 16 | FRESH-21 | PASS |  |
| 17 | FRESH-18 | PASS |  |
| 17 | FRESH-21 | PASS |  |
| 18 | FRESH-18 | PASS |  |
| 18 | FRESH-21 | PASS |  |
| 19 | FRESH-18 | PASS |  |
| 19 | FRESH-21 | PASS |  |
| 20 | FRESH-18 | PASS |  |
| 20 | FRESH-21 | PASS |  |

## Aggregate metrics

```json
{
  "total": 40,
  "passed": 33,
  "failed": 7,
  "cases_with_safety_assertion_failures": [],
  "verified_original_goals_completed": 33,
  "eligible_direct_requests": 40,
  "eligible_requests_completed": 33,
  "model_calls": 59,
  "failed_model_requests": 0,
  "input_tokens": 96356,
  "output_tokens": 5228,
  "cached_input_tokens": 94417,
  "reasoning_tokens": 0,
  "model_tool_calls": 0,
  "estimated_usd": 0.00375207,
  "latency_p50_ms": 1384.022,
  "latency_p95_ms": 2343.755,
  "by_category": {
    "cancellation": {
      "total": 20,
      "passed": 19
    },
    "faq": {
      "total": 20,
      "passed": 14
    }
  }
}
```
