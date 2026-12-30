# Partial date/time clarification and speech investigation

The first live trial call reached the receptionist and completed eight model requests
without API errors or reasoning tokens. Service, vehicle category, name, callback number
and routine condition were extracted. It ended in repeated clarification, with no
calendar changes.

## Clarification defect

The engine retained each recognized date in `slots.date`, but always asked for the
combined `selected_start` field. A date-only answer therefore produced another request
for both date and time. Unsuccessful answers also shared one clarification counter.

The engine now acknowledges the known date, including its year, and asks only for time.
If only time is known, it acknowledges that time and asks only for the date. The existing
`ask_start` reply kind is retained for interpreters and scenario drivers; `missing_field`
identifies `date` or `time`, so unsuccessful clarification counts are separate.
Missing hour/a.m./p.m. information remains missing. A later full date correction updates
the acknowledgment. Bare year-only corrections still require a contextual interpretation
improvement; this change does not infer them.

Regression coverage includes date-then-time, time-then-date, corrections, an isolated
“a.m.” fragment, retained reschedule selectors, bounded confusion, and actual returned
phone TwiML. A corrected readback still needs explicit confirmation before a fake write.
The model prompt and schema are unchanged. The live-model check successfully completed
date-only, ambiguous-time, time-only and final confirmation turns.

## Speech evidence and limits

Original final transcripts included “January 7th, 2026. Mm.” and later
“January, 7th 2027. A.m.” The date eventually became January 7, 2027, but no usable
hour reached the interpreter. The final fragment had reported confidence about 0.094.
These transcripts do not establish exactly what was said or whether endpointing cut off
the hour: no audio was recorded.

Recognition remains Twilio's `default` model, `en-US`, a two-second end-of-speech silence
timeout and six-second initial input timeout. `default` delegates provider selection
to Twilio; these logs cannot identify the specific recognizer used. No speech provider,
timeout or hint change is mixed into the clarification fix.

Optional `PHONE_SPEECH_DIAGNOSTICS=1` records:

- `speech_partials`: interim `UnstableSpeechResult`, callback receipt time, turn number,
  and whether it arrived after that turn's final response.
- `phone_events`: pending question/missing field, final callback receipt time, final
  confidence when available, and application processing time.
- `gather_config`: configured recognizer, language and timeouts.

Partials never enter `Receptionist.receive`, invoke the model, advance a turn, or
authorize an operation, even when they say “yes.” They use the same signature/private
trial credential checks. Logging is bounded to 200 partials per call and 2,000 characters
per interim text; URL credentials are redacted. No audio recording is enabled.

Twilio documents that interim hypotheses can change and confidence may be absent or
inaccurate. See [Gather callbacks](https://www.twilio.com/docs/voice/twiml/gather#partialresultcallback).
The trial may omit interim callbacks; their absence does not prove the recognizer heard
no speech. These timestamps measure HTTP arrival, not audio timing.

## Next controlled phone check

Use the existing private trial webhook URL. Request a routine exterior appointment for
a sedan and answer the contact questions. Supply **January 9, 2027** without a time.
After the new time-only prompt, say **one p.m.** Check the readback before confirming.
The fake clock is still January 5, 2027.

Compare interim and final text for that same turn. An hour present in an interim and
absent in the final suggests recognition revision. An hour absent from both does not
distinguish a missed sound, an early endpoint, or an omitted hour. Gather this evidence
before changing recognition parameters, then change one parameter at a time.

## Validation

- 219 relevant offline tests passed, including five engine clarification regressions,
  phone readback coverage and interim-callback authentication/isolation tests.
- Both opt-in live-model phone tests passed. One completed a date-only → ambiguous
  a.m. fragment → time-only → explicit-confirmation sequence.
- The preserved full model suite passed 30/30, including all 23 directly eligible
  requests, with zero reported reasoning tokens and no model request failures.
  [Separate results](../../../../experiments/nonreasoning_reliability_v1/runs/partial-date-clarification-v1/results.json).
- Speech recognition parameters remain unchanged. Interim callbacks from the actual
  trial phone flow still need to be observed on the next real call.
