# Callback-number confirmation and interim speech logging

The previous successful phone call accepted a callback number with low reported speech
confidence without reading it back. Its interim callbacks reached ngrok but all 66 were
rejected by the app: their account differed from the configured trial account and their
signatures could not be validated using that account's Auth Token.

## Callback confirmation

The phone adapter now enables `confirm_callback_phone=True` on the engine. When a new
callback number is collected, it reads the country code and each digit in groups, then
asks whether the number is correct. `confirm_phone` is a distinct conversational state.

- A yes approves the displayed callback number only. It cannot book an appointment
  or verify ownership of an existing booking.
- A no without a replacement clears the number and asks for it again, retaining the
  other booking details. A replacement number gets its own readback and confirmation.
- Changing the number after approval invalidates that approval and any pending booking
  readback. The booking still needs a fresh final confirmation.
- Unresolved answers remain bounded; correcting a number starts a fresh confirmation budget.

Phone calls use this gate regardless of speech confidence. The typed CLI and sealed
text evaluation retain their existing flow; voice confirmation is enabled by the
phone adapter, not by rewriting historical caller scripts. Prompt v6 tells Luna that
number confirmation approves neither a booking nor identity. Reasoning remains disabled.

## Log-only diagnostic ingress

Existing action endpoints and `/voice/partial` retain their authentication and account
checks. When interim diagnostics and `PHONE_DIAGNOSTIC_WEBHOOK_TOKEN` are configured,
new Gather instructions instead send partials to `/voice/speech-diagnostics` with a
separate private URL credential. The incoming webhook URL does not change.

This endpoint authenticates possession of the diagnostic credential. It does not claim
to verify the foreign account's Twilio signature. It requires the configured destination,
a well-formed Call SID, and a matching caller on a session created by the authenticated
incoming-call endpoint. Unknown sessions are discarded. Callback count/text limits remain.

The diagnostic credential is never accepted by incoming, turn, status or legacy partial
endpoints. Diagnostic records cannot change conversation state, invoke a model, advance
a turn, confirm a number, verify identity or write to the calendar. Saved records identify
their authentication mode and whether their source account matches the configured account.

Both `StableSpeechResult` and `UnstableSpeechResult` are now retained, along with sequence,
stability and receipt time. Stable-only final chunks are no longer dropped. Records can
arrive late and are associated with their original turn. Both URL credentials are redacted
from saved TwiML and hidden from settings representations; access logging remains disabled.

No audio recording, recognition-provider change or silence-timeout change is included.
The next real phone call will establish whether trial speech callbacks follow the new URL.

## Validation

- 225 relevant offline tests passed, including number rejection/replacement, independent
  booking approval, a fresh retry budget for a corrected number, duplicate webhooks,
  caller/session correlation and diagnostic credential isolation.
- Three actual-model phone checks passed with reasoning disabled, including a corrected
  number readback followed by separate phone and booking confirmations.
- The preserved 30-call text regression suite passed with prompt v6; its historical
  scripts still use the typed profile without the new voice-only contact gate.
  [Separate results](../../../../experiments/nonreasoning_reliability_v1/runs/callback-confirmation-v6/results.json).
- All 66 recovered interim records from the previous call were replayed on localhost
  and saved by the log-only endpoint, with zero model calls and zero calendar writes.
  No captured caller speech was retransmitted through the public tunnel in that replay.
