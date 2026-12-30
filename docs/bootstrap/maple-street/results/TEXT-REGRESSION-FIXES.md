# Text POC regression fixes

December 29, 2026. Current prompt: `system1-extractor-v3`.

The three issues from the [fresh-call first-pass findings](../../../../experiments/fresh_calls_v1/FINDINGS.md)
were fixed in this order. The sealed cases, evaluator, original transcripts, and
first-pass scores were not changed or overwritten. These cases are now regression
material, not a new held-out evaluation.

## 1. Late condition disclosure survives into the staff message

The harness previously retained only the opening utterance for a callback message.
A later mold disclosure triggered the correct handoff but disappeared from the message.
It now retains completed caller turns in order, including later disclosures and
corrections. The callback readback uses that context without duplicating the latest
message request. Partial turns are excluded. Saving still requires confirmation;
declining saves nothing, and the special condition does not authorize a booking.

Three new offline regression cases reproduced the omission before the fix and passed
after it. The real-model `FRESH-29` regression also passed.

## 2. Hours and address questions use configured business facts

Every FAQ previously entered the service-pricing handler and asked for a package.
Both interpreters now identify FAQ topics; the model returns a validated `faq_topics`
array rather than generating business facts. The harness renders configured weekly
hours, timezone, date exceptions, and the fixed-location drop-off address. A combined
business/service question retains its topics while clarifying the vehicle/package.

Five new offline cases failed before implementation and passed afterward, including
changed hours/address configuration and the model-output-to-harness boundary.
Invalid model FAQ topics are also rejected. The real-model `FRESH-22` regression passed.

## 3. One operation among several bookings does not trigger multi-operation handoff

The model treated the number of existing appointments as the number of requested
operations. Live tests reproduced this for moving one of two appointments and
cancelling just one of several bookings. The prompt now explicitly distinguishes
those counts: verification and exact booking selection remain the harness's job.
Excluding a different service while selecting a booking is not a multi-package request.
Requests to change multiple appointments or book multiple vehicles still require handoff.

The real-model `FRESH-14` regression now verifies identity, selects the existing booking,
reschedules only that booking after confirmation, and leaves the unrelated booking intact.
Live semantic checks passed for both single-operation phrasings and both multi-operation
or multi-vehicle controls.

## Verification

Offline receptionist/configuration/evaluation checks: **175 passed**.
Live model regression checks: **9 passed**, comprising the three original failure cases,
four operation-count checks, and the two existing deferral/continuation checks.
Ruff and `git diff --check` passed.

```sh
.venv/bin/python -m pytest -q tests/test_bootstrap_config.py tests/test_receptionist.py tests/test_receptionist_scenarios.py tests/test_model_interpreter.py tests/test_fresh_call_evaluation.py
.venv/bin/ruff check receptionist scripts/validate_bootstrap.py tests/test_bootstrap_config.py tests/test_receptionist.py tests/test_receptionist_scenarios.py tests/test_model_interpreter.py tests/test_model_conversation_live.py tests/test_fresh_call_evaluation.py
RUN_LIVE_MODEL_TESTS=1 .venv/bin/python -m pytest -q tests/test_model_conversation_live.py
git diff --check
```

The live command uses the configured API key and incurs model charges for synthetic calls.
The first sandboxed attempt could not reach inference; the network-enabled reproduction
passed the first two fixed cases and multi-operation controls while exposing the third
issue. After the operation-count prompt fix, all nine live tests passed.

No full 30-call live batch was rerun. These targeted results do not establish a new
30/30 result, a real-world completion rate, or general reliability. Calendar, identity,
and message storage remain local fakes; real transfers and email delivery are future work.
