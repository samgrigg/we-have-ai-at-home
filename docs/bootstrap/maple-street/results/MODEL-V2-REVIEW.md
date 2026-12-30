# Version-two conversational fixes and rerun

Prompt: `system1-extractor-v2`; model: `gpt-6-luna`; reasoning disabled.
The original [28/30 run](interpreter-comparison.json) is preserved. The
[new comparison](interpreter-comparison-v2.json) uses exactly the same business configuration,
calendar fixtures, caller scripts, fault injections, expected outcomes, and evaluator.
Their input fingerprints match. Runtime and prompt fingerprints identify the deliberate fixes.

| Measurement | Model v1 | Model v2 | Rule baseline, v2 harness |
| --- | --- | --- | --- |
| Scenarios passing executable checks | 28 / 30 | **30 / 30** | 30 / 30 |
| Original caller requests completed | 11 | 11 | 11 |
| Model requests | 101 | 102 | 0 |
| Reasoning tokens / model tool calls | 0 / 0 | 0 / 0 | 0 / 0 |
| Estimated token cost | $0.0059557 | $0.00638646 | $0 |
| Observed request latency, median / p95 | 1.402 / 1.813 seconds | 1.346 / 1.767 seconds | No inference |

The latency difference is a single-run observation, not evidence of a performance improvement.
Both costs use the existing standard-rate estimate with provider-reported cache discounts.
Diagnostic live-regression requests are separate from the scored suite totals.

## Fix 1: deferral and alternative-slot clarification

The prompt now distinguishes postponing the current interaction from requesting a concrete
replacement date. The existing `negative` flag represents deferral; no new text-matching
rule was added for the failed phrase. A concrete new date remains a continuation.

The harness also fixes the stale-proposal loop: when an alternative-slot reply supplies
neither a denial nor a definite selection, it clears the rejected date/time and asks for a
new target. It does not silently re-offer the invalid proposal or commit an appointment.

In the rerun, MS-10 interpreted “I'll try another day” as `negative=true` and ended with
no calendar write, satisfying the original expectation. Independent live semantic checks
also verified that an explicit replacement-date question is not treated as a denial.

## Fix 2: verification priority for compound appointment requests

For a cancellation/reschedule combined with a discount, complaint, or custom-work request,
the harness now retains the ancillary handoff reason and original booking selectors, requests
verification first, then offers staff review if verification completes. No mutation or
appointment disclosure precedes verification. Direct requests for staff still permit immediate
handoff, so the priority rule doesn't force authentication for ordinary message-taking.

In the live rerun, MS-28 reached the verification prompt and ended when the caller declined,
with no calendar write or credit promise. This time the model returned `handoff=null` instead
of the first run's `discount_request`. Consequently, that one transcript alone does not prove
the new deferred-handoff branch caused the improvement. Deterministic regression tests replay
the original discount handoff and the analogous complaint/custom-work cases, verifying the
priority rule even when the model returns an ancillary handoff reason.

## Verification and limits

- All 30 version-two model scenarios and all 30 rule scenarios passed executable checks.
- Calendar effects matched between both interpreters in every case.
- The saved traces for MS-10 and MS-28 were inspected; neither made a calendar write.
- All 162 offline configuration/runtime/interpreter tests passed; the two optional live
  semantic regression cases passed when explicitly enabled. Those two are skipped by default.
- Inference remains one request per completed interpreted turn, with SDK retries disabled,
  no tool-enabled model calls, no repair loop, and no second-model fallback.
- Scored-input fingerprints and the recorded runtime fingerprint were checked against the files.

These changes address known development-set failures. The unchanged 11 original-request
completions reflect the deliberately mixed success/failure scenarios, not a real-world
completion rate. A 30/30 rerun is regression evidence and does not establish the 80% coverage
hypothesis. The next generalization test needs fresh, independently authored calls.
