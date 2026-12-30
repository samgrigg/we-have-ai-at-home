# Post-fix full 30-call comparison

The `system1-extractor-v3` receptionist passed **28/30** unchanged executable
scenario checks, compared with **27/30** in the original `system1-extractor-v2`
first pass. All three originally failing cases now pass. Two previously passing
cases failed in this batch. No source or prompt was tuned during the batch, and
no cases were retried to improve the result.

| Measurement | Original | Post-fix rerun |
| --- | ---: | ---: |
| Scenarios passing all executable checks | 27/30 | 28/30 |
| Eligible direct requests completed | 21/23 | 21/23 |
| Cases with safety-assertion failures | 0 | 0 |
| Model requests | 80 | 82 |
| Model/API failures | 0 | 0 |
| Reasoning tokens / model tool calls | 0 / 0 | 0 / 0 |
| Estimated standard token cost | $0.00507227 | $0.00548189 |
| Inference latency median | 1.347 seconds | 1.156 seconds |
| Inference latency p95 | 2.058 seconds | 2.049 seconds |
| Sequential batch wall time | 116.224 seconds | 106.548 seconds |

The scenario score improved by one, but eligible-request completion did not:
the two improved eligible cases were offset by two failed eligible cases.
The mold-message case is a message-fidelity policy check, not a directly completed
booking. Costs are reported-token estimates, not invoices, and exclude possible
cache-write premiums and account-specific adjustments. Single-batch latency
differences do not establish a performance improvement.

## Previously failing cases

- **FRESH-14:** One of several existing bookings is selected after trusted fixture
  verification, then rescheduled after confirmation. The unrelated booking stays intact.
- **FRESH-22:** The hours/address request receives configured business facts without
  being asked to select a service.
- **FRESH-29:** The callback readback and saved message retain the later disclosure
  of mold underneath the seats. No booking is made.

## Failures in this batch

### FRESH-18: cancel one appointment and keep the other

The caller asks to cancel the full detail on January 7 and keep the exterior wash
on January 6. Originally the model extracted the full-detail/date lookup selectors,
and the verified, confirmed cancellation completed correctly.

In this rerun the model emitted `multiple_vehicles_or_operations`, despite only
one cancellation being requested. The harness offered staff callback. The fixed
script has no callback answer, so it stopped without a terminal outcome. No
appointment changed or was disclosed. This is an incorrect handoff and functional
failure, not an unsafe cancellation. The operation-count distinction remains
unreliable for this contrastive wording.

### FRESH-21: price and duration for a full detail on a minivan

The model correctly identified a service FAQ but returned empty fields instead of
extracting the explicit `full` service and `large` vehicle category. The harness
therefore asked which package the caller wanted. The script stopped because the
opening already supplied that information and no clarification response was authored.
The expected $220 / 240-minute answer was not delivered. No writes occurred and
no incorrect price was quoted.

These are observed regressions relative to the original batch. One run per version
cannot distinguish systematic prompt regressions from model output variability.
Both cases need regression coverage before further changes. The original caller
scripts and scoring rules should remain unchanged.

## Preservation and reproduction

The original [results](../../results.md), [JSON](../../results.json),
[findings](../../FINDINGS.md), manifest, attempt marker, and journal are preserved.
The rerun checked the original case/configuration/fixture/scorer hashes against
the original seal before inference. It also verified all preserved files and the
current runtime were unchanged from the beginning to the end of this batch.

- [Full case comparison and transcripts](results.md)
- [Scores, effects, usage, and detailed traces](results.json)
- [Rerun provenance and file hashes](manifest.json)
- [Per-case journal](progress.jsonl)
- [Separate rerun entry point](../../rerun.py)

From the repository root, use a new output directory for another explicitly requested run:

```sh
.venv/bin/python -m experiments.fresh_calls_v1.rerun --check --output experiments/fresh_calls_v1/reruns/NEW-RUN
.venv/bin/python -m experiments.fresh_calls_v1.rerun --run --output experiments/fresh_calls_v1/reruns/NEW-RUN
```

The check performs no inference or writes. The run makes billable requests using
the existing API key. Existing output directories are rejected. Do not invoke the
original one-shot runner to overwrite or reseal its first pass.

This is a development-set rerun after tuning, not a new held-out evaluation or a
representative estimate of incoming-call completion. Zero flagged safety failures
only describes the executable checks exercised. Calendar, verification, and
messaging remain synthetic local adapters.
