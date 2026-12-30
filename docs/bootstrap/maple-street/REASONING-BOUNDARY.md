# Boundary between non-reasoning interpretation and reasoning fallback

Decision baseline: December 29, 2026, after the full v3 regression rerun.

The intended architecture uses inexpensive non-reasoning interpretation for routine
requests, with a bounded reasoning fallback for harder interpretation. This document
marks the proposed boundary and the evidence needed to validate it. It does not
implement a router or enable reasoning in the current POC.

The subsequent [same-model comparison](../../../experiments/reasoning_comparison_v1/README.md)
ran FRESH-18 and FRESH-21 once each with effort `none` and `low`. Both passed in both
arms; the low arm reported reasoning tokens. This shows non-reasoning success is
possible, but does not establish reliability or a reasoning advantage.

The later [repeated non-reasoning evaluation](../../../experiments/nonreasoning_reliability_v1/README.md)
reproduced unnecessary multi-operation handoff and omitted FAQ fields, then addressed
both with explicit extraction instructions in prompt v5. Its before/after measurements
are the current reliability evidence. Reasoning routing remains a proposal; neither
these two calls nor their earlier failures establish that a reasoned fallback is needed.

"Zero reasoning" means the application's operational setting: `reasoning_effort="none"`
with zero reported reasoning tokens. It is not a claim about the model's internal
computation. A failure under that setting does not prove that reasoning is required;
extraction defects, missing context, and application bugs need separate diagnosis.

## Responsibility boundaries

| Layer | Appropriate work | Example | Current evidence/status |
| --- | --- | --- | --- |
| Deterministic application code | Configuration lookup, arithmetic, scheduling constraints, identity/confirmation gates, writes and reconciliation | Check hours and cleanup buffers; retrieve an approved price | Implemented; model reasoning must not replace these checks |
| Non-reasoning interpretation | Recognize intent, extract explicit fields, normalize supported terms, interpret straightforward answers | "Full detail for a minivan" -> `full`, `large` | Implemented; the scope is intended, but reliability remains under evaluation |
| Bounded reasoning interpretation | Resolve relationships among entities, contrastive instructions, or corrections when enough facts are available | "Cancel the full detail; keep the exterior appointment" | Candidate fallback scope; initial matched trials found success with both settings, with no demonstrated reasoning advantage |
| Clarification or staff | Missing facts, unresolved ambiguity, unsupported business work, or decisions requiring business authority | Two equally matching bookings; a requested discount; mold assessment | Clarify or hand off; extra model computation cannot supply permission or missing facts |

## Working border

Keep a request on the non-reasoning path when it can be expressed as a supported
intent plus explicit fields, using a configured synonym/category mapping and the
current pending question. Examples include:

- "Exterior for a sedan on January 8 at 1 p.m."
- "What are your hours and address?"
- "How much and how long for a full detail on a minivan?"
- A straightforward name/phone answer, confirmation, or denial.
- "There is mold underneath the seats": recognize the configured special condition
  and let the harness require staff review.

Mark a request as a reasoning-fallback candidate when correct interpretation depends
on relationships rather than just detecting entities or keywords. Examples include:

- Distinguishing the appointment to cancel from another appointment to preserve.
- Distinguishing several existing bookings from several requested operations.
- Resolving references such as "the other one" using supplied, verified context.
- Reconciling a correction with an earlier selection without merging old/new values.

These are provisional complexity labels, not proof that non-reasoning models cannot
handle them. The reasoned path must receive the necessary context; it must ask for
clarification when the referent remains ambiguous. Additional computation cannot
recover a fact that was never supplied.

## How the observed failures fit

| Case | Classification | Why |
| --- | --- | --- |
| FRESH-18: cancel full detail, keep exterior | Candidate for bounded reasoning | The operation applies to one entity while explicitly preserving another. The original non-reasoning run passed and v3 failed, so reasoning necessity is unproven. |
| FRESH-21: price/duration for full detail on minivan | Non-reasoning extraction defect | The service and vehicle category are explicit. The model omitted them; price/duration lookup belongs in code. This should not be declared inherently reasoning-dependent. |
| FRESH-14: change one of several existing bookings | Candidate for bounded reasoning | Interpretation must distinguish the number of existing appointments from requested operations. Verification and exact selection remain application responsibilities. |
| FRESH-22: hours/address | Deterministic FAQ support plus non-reasoning topic recognition | The old harness lacked the correct response path; model reasoning would not repair that implementation gap. |
| FRESH-29: late mold disclosure omitted from message | Application state/message fidelity defect | The model already recognized the special condition. Preserving completed caller turns fixed the omission. |

Evidence: [original first pass](../../../experiments/fresh_calls_v1/FINDINGS.md),
[post-fix full rerun](../../../experiments/fresh_calls_v1/reruns/post-fixes-v3/FINDINGS.md),
and [targeted fixes](results/TEXT-REGRESSION-FIXES.md).

## Proposed escalation contract

The following is a design target, not current runtime behavior:

1. Interpret routine turns without reasoning.
2. Route a relationship-heavy request, an interpretation conflict, or a demonstrably
   incomplete extraction to one bounded reasoning attempt. Also allow clarification
   when information is missing. A valid JSON schema alone does not establish semantic
   completeness, and the first model's self-confidence is not a sufficient router.
3. Give the reasoned interpreter only the relevant utterances, current state, approved
   vocabulary, and verified selectors needed for interpretation. Keep case IDs,
   expected answers, and hidden appointment details out of its inputs.
4. Return proposed fields/intent or a clarification/handoff disposition through a
   validated contract. The reasoning stage cannot call the calendar, verify a caller,
   invent business policy, or authorize a write. Corrections invalidate prior readback
   where required; existing confirmation and identity gates still apply.
5. Cap reasoning tokens, latency, and attempts. If unresolved, clarify or offer staff
   callback rather than recursively retrying or guessing.

Unsupported work remains staff work even when its interpretation is clear. A caller's
request for a human should not be delayed by a reasoning attempt.

## Evidence required before enabling routing

Label request complexity before inference, independently of whether a model passes.
Preserve the current 30 calls as regression material and add separate, unseen wording
for evaluating generalization. Do not label every failed case as needing reasoning
after seeing the result.

Compare repeated, matched trials using the same utterances, relevant context, schema,
and scoring. Where supported, compare the same model with reasoning disabled/enabled;
if model or context also changes, report that confound. A stronger model succeeding
does not by itself prove that reasoning was the cause.

Measure extraction accuracy, requested-operation correctness, completion, incorrect
writes/disclosures, unnecessary clarification/handoff, latency, and cost separately.
Measure the router's missed hard cases and unnecessary escalations as well as the
reasoning stage's success. Keep unsuccessful attempts in the denominator.

Record exact protected request/response snapshots, prompt/model/config versions,
application branch reasons, and state changes. Use checkable source spans for entity
and operation assignments where useful; do not depend on a generated explanation as
an authoritative account of internal computation. Current traces expose normalized
interpretations and effects, not a model reasoning transcript.

The boundary becomes operational only when the routed system demonstrates reliable
improvement at an acceptable cost and latency. Until then these are intended scopes
and experimental hypotheses, not a measured split of real business call volume.
