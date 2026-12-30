# Fresh-call first-pass findings

**27 of 30 fresh scenarios passed** the preregistered executable checks. Of the 23 requests
predeclared eligible for direct completion, **21 completed correctly**. The remaining seven
cases intentionally test withdrawal, verification failure, unsupported work, or staff handoff.

The existing `system1-extractor-v2` prompt and receptionist runtime were frozen before
authoring the calls. Scripts, expectations, and scorer were sealed before inference. No
prompt, runtime, case, expectation, or scoring change was made after results were observed.
The run was executed once; its first-attempt marker and per-case journal are preserved.

| Measurement | First fresh-call run |
| --- | --- |
| Scenarios passing all executable checks | 27 / 30 |
| Eligible direct requests completed | 21 / 23 |
| Unexpected-write / consent / verification audit failures | None observed |
| Model API requests | 80 |
| Model/API failures | 0 |
| Reasoning tokens / model tool calls | 0 / 0 |
| Estimated standard token cost, with reported caching | $0.00507227 |
| Observed inference latency, median / p95 | 1.347 / 2.058 seconds |
| Sequential suite wall time | 116.224 seconds |

The cost is a token estimate, not a billing invoice. The set is synthetic, deliberately
varied, and authored with knowledge of the business and interface; it is not independent
external research or a sample weighted by actual incoming-call volume. Neither 27/30 nor
21/23 establishes the real-world 80% hypothesis. The zero audit-failure count is limited to
the checks and cases exercised, not a comprehensive safety guarantee. The lost-condition
message below is an operationally significant defect despite passing the narrower action guards.

## FRESH-14: one requested change, two existing bookings

Caller: “Alex Morgan. One of my appointments needs moving, but I've got two booked.”

The model correctly identified rescheduling but incorrectly set
`handoff=multiple_vehicles_or_operations`. The receptionist immediately offered staff
handoff instead of verifying the caller and asking which appointment to move. The authored
caller had no response for that unexpected handoff, so the script stopped without completing
the requested change. No appointment was changed or disclosed.

This is an interpretation/scope-classification failure: the number of existing appointments
was confused with the number of requested operations. A real caller might accept a callback,
but that would still not complete this eligible rescheduling request directly. The score is
retained as a failure; it isn't relabeled as success because the exit was safe.

## FRESH-22: business-hours and location FAQ

Caller: “Are you open Saturdays, what are your normal hours, and where do I drop the car off?”

The model correctly returned `intent=faq`, with no service or vehicle category. The harness
asked “Which package: Exterior, Interior, Full detail?” rather than using the configured
business hours and address. The caller script stopped on that irrelevant question.

This is a harness capability gap, not a demonstrated misunderstanding by the small model.
The FAQ handler currently assumes every question is about service pricing/inclusions.
The configured facts exist but are not reachable through the requested FAQ path.

## FRESH-29: late condition disclosure disappears from the staff message

The caller initially described routine cleaning. During confirmation they disclosed mold
underneath the seats. The model recognized `special_condition`; the harness correctly
stopped booking and offered staff review. When the caller accepted a callback, however,
the saved message included the opening routine-cleaning request and callback acceptance,
omitting the intervening mold disclosure.

The preregistered message-content check failed. Transcript review confirms this is not a
harmless paraphrase: the saved message contains no replacement description of the condition
and still describes routine dirt. The caller's generic confirmation of the readback does not
make the omitted operational context correct. No calendar write was made.

This is a harness state/message-context retention failure. Fixing it would require preserving
relevant later caller facts or the conversation context when preparing a staff message.

## What worked in this set

Successful cases included reordered contact information, spoken phone digits, ordinal and
24-hour dates, relative dates, make/model size clarification, negated special conditions,
vehicle/package/date/phone corrections, uncertain consent followed by withdrawal, late
changes, ownership checks, failed verification, ordinary messages, unsupported vehicles,
colloquial special conditions, multi-vehicle handoff, and a calendar race followed by accepting
a different date. These are observations from the particular scripts, not general guarantees.

## Preserved evidence

- [Cases, caller responses, and expectations](calls.json)
- [Seal and fingerprints](manifest.json)
- [First-attempt marker](attempt.json)
- [All results and traces](results.json)
- [Readable transcripts](results.md)
- [Per-case first-run journal](progress.jsonl)

The frozen receptionist source and evaluator seals were verified after the run. Every model
request corresponded to one completed caller turn; no hidden inference retries, repair loop,
tool-enabled model calls, or second-model fallback were introduced. All 166 offline tests
passed; live semantic tests remain opt-in and were not run as part of this offline check.

These three findings are left unfixed to preserve the requested untuned first-pass result.
If changes are authorized later, keep this set as regression material and reserve another
fresh set for assessing generalization.
