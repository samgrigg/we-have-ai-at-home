# Non-reasoning reliability findings

Both reported inconsistencies reproduced under prompt v3. The v5 prompt changes passed
the repeated originals, paraphrases/negative controls, and full regression suite.
The model, schema, caller scripts, fixtures, settings, and scoring stayed unchanged.

| Case | v3 baseline | Isolated cancellation fix (v4) | Combined fix (v5) |
| --- | ---: | ---: | ---: |
| FRESH-18: cancel full detail, retain exterior | 19/20 | 20/20 | 50/50 |
| FRESH-21: full detail/minivan price and duration | 14/20 | Not sampled | 50/50 |

## Observed defects and repairs

The cancellation failure emitted `multiple_vehicles_or_operations` for one cancellation
plus a preservation constraint. Its lookup retained only the full-detail selector, omitting
the date. One passing baseline extraction also omitted the date; the fixture still had a
unique full-detail match. The v4 instruction explicitly excludes preserved appointments
from operation counts and lookup selectors. All 20 isolated v4 trials and all 50 combined
v5 trials extracted the January 7 full detail, with no handoff. Each completed cancellation
used verified identity and explicit confirmation; the January 6 exterior stayed unchanged.

All six failed FAQ extractions recognized `faq_topics=["service"]` but returned empty
fields, leading to `ask_service`. V5 explicitly requires topic detection and field extraction
together. All 50 combined trials extracted `full` and `large`; the application returned
the configured $220 / 240-minute quote. Missing details are still left null in live controls.

## Broader validation

- [33/33 paraphrase/control trials](runs/variants-v5/results.md): reversed preservation
  clauses, three FAQ paraphrases, previous failure cases, and genuine multiple operations.
  Two actual cancellations and two vehicles still required staff callback.
- [30/30 full-suite calls](runs/full-v5/results.md): all 23 eligible direct requests
  completed. Expected handoffs, denial paths, consent and identity gates also passed.
- 16/16 opt-in live regression tests passed, including partially specified service FAQs.
- 186 offline receptionist/configuration/evaluation tests passed. Ruff and whitespace checks passed.

No saved batch reported reasoning tokens, tool calls, API failures, or safety assertion
failures. Across all five batches, 223 trials were saved, including all seven baseline
failures. Estimated token cost for those batches was $0.02696; live pytest requests are additional.

## Provenance and limits

[Audit](audit.json) confirms the preserved original files are unchanged; final sources
matched all three frozen v5 manifests; and every matched opening request differed from
baseline only in its system prompt. All responses resolved to `gpt-6-luna`. The final
opening extractions had exactly one normalized pattern per target across 50 trials each.

These are development-set synthetic trials with a small number of paraphrases. Zero
failures in this sample does not establish a zero production failure rate, especially for
the rarer cancellation defect. No reasoning router or integration was added.

[Baseline trial report](runs/baseline-v3/results.md) · [Cancellation-only report](runs/cancellation-v4/results.md)
· [Combined repeated-call report](runs/combined-v5/results.md)

## Baseline failures

| Trial | Case | Final reply | Opening extraction |
| ---: | --- | --- | --- |
| 2 | FRESH-21 | ask_service | `{"faq_topics": ["service"], "fields": {}, "handoff": null, "intent": "faq", "lookup": {}}` |
| 3 | FRESH-18 | callback | `{"faq_topics": [], "fields": {"name": "Alex Morgan"}, "handoff": "multiple_vehicles_or_operations", "intent": "cancel", "lookup": {"service_id": "full"}}` |
| 4 | FRESH-21 | ask_service | `{"faq_topics": ["service"], "fields": {}, "handoff": null, "intent": "faq", "lookup": {}}` |
| 11 | FRESH-21 | ask_service | `{"faq_topics": ["service"], "fields": {}, "handoff": null, "intent": "faq", "lookup": {}}` |
| 12 | FRESH-21 | ask_service | `{"faq_topics": ["service"], "fields": {}, "handoff": null, "intent": "faq", "lookup": {}}` |
| 13 | FRESH-21 | ask_service | `{"faq_topics": ["service"], "fields": {}, "handoff": null, "intent": "faq", "lookup": {}}` |
| 14 | FRESH-21 | ask_service | `{"faq_topics": ["service"], "fields": {}, "handoff": null, "intent": "faq", "lookup": {}}` |

Full request snapshots, raw structured responses, transcripts, effects, and scores are
retained separately in each batch's `manifest.json`, `progress.jsonl`, and `results.json`.
