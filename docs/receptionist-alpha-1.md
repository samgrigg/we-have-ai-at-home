# Receptionist Alpha 1 punch list

Proposed scope, following the working phone POC and monorepo migration.
Goal: a dependable receptionist for one pilot business, with a small set of supported
workflows. These are implementation tasks, not claims that integrations already work.

## 1. Real calendar integration

- [ ] Start with Google Calendar, the previously discussed first provider, using a
  dedicated test calendar before connecting the pilot business's calendar.
- [ ] Connect availability, booking, and the supported reschedule/cancel operations;
  retain configured business hours, service durations, buffers and explicit confirmation.
- [ ] Use the real clock and business timezone instead of the frozen fixture date.
- [ ] Handle concurrent bookings, external edits, retries and uncertain write outcomes.
  Persist operation receipts; reconcile a timed-out write before attempting another.
- [ ] Implement caller verification before disclosing or changing an existing appointment.
  Until verified change/cancel flows pass, route those requests to staff.
- [ ] Test unavailable credentials, calendar outages and reconnect/revocation. An unavailable
  calendar must lead to a supported fallback rather than an invented opening or success.

## 2. Passable voice and reliable phone turns

- [ ] Choose and test a voice that the pilot owner considers clear and natural enough.
  Include names, phone numbers, dates, prices and longer replies in listening tests.
- [ ] Measure end-of-speech to first audible response; reduce awkward pauses and assess
  speech cutoff, interruption and recovery through actual telephone calls.
- [ ] Investigate final speech callbacks that fail to arrive even when interim transcripts
  contain the answer. Keep interim text log-only; it must not authorize a write.
- [x] Retain callback-number readback and explicit approval. Make “change”/“that's wrong”
  ask for a replacement number, and test misheard digits and repeated corrections.
  Read back ten US digits, assuming the country code. See the
  [correction verification](bootstrap/maple-street/results/CALLBACK-CORRECTION.md).
- [ ] Retain known context during clarification; ask only for missing or corrected details.
- [ ] Move beyond trial restrictions and verify a complete end-to-end call. The latest
  call stopped before the final service answer reached the handler; its cause is unconfirmed.

## 3. Harness and evaluation improvements

Here, “harness” includes both the conversation runtime and the evaluation tools.

- [ ] Add regressions for the observed phone failures: misheard names/digits, “change”
  during callback confirmation, silence, and interim-without-final speech callbacks.
- [ ] Support controlled local replay through the phone adapter, preserving webhook order,
  duplicate delivery, timeouts and delayed callbacks. Keep real caller data private.
- [ ] Add integration scenarios for real calendar effects, accepted/unanswered transfers,
  message persistence and email failure/retry, with isolated test destinations.
- [ ] Run difficult calls repeatedly with reasoning disabled to measure inconsistency.
  Preserve original results and save each new run separately with configuration provenance.
- [ ] Add fresh, held-out caller scripts and a representative routine-call set alongside
  the existing boundary-heavy suite. Score successful completion separately from safe handoff.
- [ ] Report correctness, unintended writes/disclosures, unnecessary clarification/handoff,
  speech failures, end-to-end latency and full call cost. Require no unsafe writes or
  disclosures in the release evaluation; agree other pilot targets before acceptance.

## 4. Staff transfer and transcribed-email fallback

- [ ] Transfer to configured owner/staff destinations, respecting availability and a bounded
  timeout/attempt sequence. Require acceptance so personal voicemail is not a handoff.
- [ ] If nobody accepts, return to message capture and confirm the callback number.
  Preserve the request, relevant details and any action already taken.
- [ ] Persist the message and transcript, email designated staff, and retry/alert on failed
  delivery. Provide a minimal way for staff to review and acknowledge messages.
- [ ] Provide message capture when the conversational agent or calendar cannot continue;
  verify the outage fallback independently of the main application where needed.

No outsourced answering service is planned. Do not promise a response time the business
has not approved. See [the agreed flow](receptionist-pricing.md#transfer-and-message-fallback).

## 5. Persistence, monitoring and pilot operations

- [ ] Persist call/session state, messages and operation outcomes; verify restart recovery
  without duplicate bookings or lost callback requests.
- [ ] Capture terminal call status reliably and reconcile calls missing the completion
  callback. The latest real call ended in Twilio but remained open in the local snapshot.
- [ ] Monitor call volume, agent outcomes, speech failures, transfers, pending messages,
  delivery failures and latency, with alerts that reach the pilot operator.
- [ ] Measure telephony, speech, model, transfer-leg, storage and email costs together;
  track onboarding spend separately against the existing planning assumptions.
- [ ] Use a stable pilot endpoint and provide a practical pause/route-to-staff control.
  Set access and retention rules for transcripts, messages and any optional recordings.

## 6. Free, bounded onboarding and owner acceptance

- [ ] Follow the [onboarding process](receptionist-onboarding.md): collect business material,
  interview the owner about rules and gotchas, and produce reviewable configuration/tests.
  Human-led setup is sufficient for Alpha 1.
- [ ] Configure the actual calendar, staff destinations, message recipients and forwarding.
- [ ] Keep standard onboarding free to the customer; record model spend and human setup
  time against the proposed $100 total-cost allowance rather than assuming it is measured.
- [ ] Have the owner call the configured agent, test routine and exception scenarios,
  and approve the tested configuration before enabling customer traffic.

## Suggested delivery order

1. Fix phone-turn/callback correction gaps and improve replay/regression coverage.
2. Connect a dedicated real calendar and verify write/recovery behavior.
3. Implement staff transfer and durable message/email fallback.
4. Finish voice/latency tuning, monitoring and a complete telephone acceptance run.
5. Onboard and obtain acceptance from one pilot business; enable limited live traffic.

Voice trials and harness work can proceed alongside calendar integration. Choose the
initial supported calendar operations explicitly; unsupported changes go to staff.

## Later unless the pilot requires them

Automated onboarding interviews, full self-service billing/customer dashboards, additional
calendar providers, outsourced human answering, and visible reasoning-trace experiments.
Keep the current non-reasoning runtime unless measured reliability requires a change.
The proposed subscription packages remain in [pricing](receptionist-pricing.md);
automating their billing is separate from proving Alpha 1 works.
