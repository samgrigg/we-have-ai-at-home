# Repeated non-reasoning reliability evaluation

[Findings and before/after comparison](FINDINGS.md): cancellation improved from 19/20
to 50/50, and the minivan FAQ from 14/20 to 50/50. The final prompt also passed 33/33
variant/control trials and the full 30/30 regression suite, with reasoning disabled.
All earlier results and the seven reproduced baseline failures remain saved separately.

This experiment addresses the inconsistent FRESH-18 cancellation and FRESH-21 service
FAQ before integrations. It uses the existing `gpt-6-luna` model with
`reasoning_effort="none"`, the unchanged strict schema, 512 completion tokens,
15-second request timeout, and zero automatic retries. The model proposes fields;
the application still owns verification, confirmation, prices, and calendar writes.

Every trial starts a new conversation and restores the synthetic fixtures. The two
target scripts, trusted signals, business configuration, fixture clock, and original
scorer remain unchanged. Case IDs and expected outcomes are never sent to the model.
Trials are interleaved by case. Separate validation batches may run concurrently.

The recording interpreter is the existing comparison adapter with effort fixed to
`none`. An offline equivalence test in `tests/test_reasoning_comparison.py` verifies
that its request is identical to the production interpreter's request. It retains
the full structured response and request snapshot; no internal reasoning is requested
or collected. Per-trial records include application interpretations, replies, effects,
usage, resolved model, latency, and all scoring failures.

Each new output directory contains a pre-inference manifest with prompt/schema/input
snapshots and source hashes, a flushed append-only trial journal, and aggregate results.
Existing output directories are rejected. Failed trials stay in the denominator;
an unsuccessful batch exits with status 1 after saving its results.

## Failure patterns and changes

The [v3 baseline](runs/baseline-v3/results.json) reproduced both problems:

- FRESH-18: 19/20 passed. The failed extraction treated keeping the exterior booking
  unchanged as another operation, emitted a multi-operation handoff, and omitted the
  cancellation date. No calendar write occurred.
- FRESH-21: 14/20 passed. Each failure recognized the service FAQ but omitted both
  service and vehicle category, leading to `ask_service` instead of the configured quote.

All seven baseline failures were valid-schema semantic failures, with no API errors,
reported reasoning tokens, or safety assertion failures. These observable outputs
identify the failure patterns; they do not reveal the model's internal computation.

Prompt v4 explicitly treats preservation as a constraint and restricts lookup selectors
to the appointment being changed. Its isolated [cancellation batch](runs/cancellation-v4/results.json)
passed 20/20. Prompt v5 additionally makes FAQ topic detection and entity extraction
simultaneous requirements, retaining supplied fields and leaving missing details null.
No model, engine policy, scoring rule, schema, retries, or reasoning setting changed.

The additional [variant scripts](variants.json) were written before their first model
evaluation. They include reversed and negative preservation clauses, service FAQ
paraphrases, prior problem cases, two vehicles, and two actual cancellations. The last
two must still hand off; multi-cancel also asserts that both bookings remain unchanged.
Opt-in live regressions separately check partially specified service FAQs so that the
fix cannot simply invent missing service/category values.

## Running a new batch

Run from the repository root, with the existing API credentials available:

```sh
.venv/bin/python -m experiments.nonreasoning_reliability_v1.run \
  --output new-target-batch --repeats 50
.venv/bin/python -m experiments.nonreasoning_reliability_v1.run \
  --output new-variant-batch --suite variants --repeats 3
.venv/bin/python -m experiments.nonreasoning_reliability_v1.run \
  --output new-full-batch --suite full --repeats 1
RUN_LIVE_MODEL_TESTS=1 .venv/bin/python -m pytest -q tests/test_model_conversation_live.py
```

These make billable requests. Costs recorded in results are usage-based estimates,
not invoices. This is a synthetic development-set evaluation, not production traffic
or a statistically conclusive reliability guarantee. A clean finite sample does not
prove a zero failure rate; retain monitoring and staff/clarification paths.

Earlier experiments and results are preserved, including all failed trials. The v3
baseline manifest captures the earlier variant set; the two true multi-operation
controls were added before the v4/v5 batches and are snapshotted in those manifests.
