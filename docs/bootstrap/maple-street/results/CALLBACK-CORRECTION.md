# Callback-number correction and ten-digit readback

## Failure and change

The latest phone log showed the final transcript “Change.” reaching a pending callback
number confirmation. The model returned no replacement number and neither confirmation
flag, so the engine repeated the old readback. A new signed-local-webhook live-model test
reproduced that failure before the fix. The rule baseline instead interpreted the same
word as a request to reschedule an appointment.

Prompt `system1-extractor-v7` explicitly treats a correction/re-entry request without digits
at `confirm_phone` as rejection of that number, with no appointment intent change. The rule
baseline recognizes the corresponding standalone commands in that same context. The
existing engine rejection branch clears the number and asks for a replacement while
retaining other booking details. Replacement numbers still require readback and approval;
number approval never authorizes the booking.

Phone and message callback readbacks now speak only the ten US digits in groups of
three, three and four. Callers can give ten digits without a country code. The `+1` prefix
is retained internally for integrations. No recording, speech provider or voice selection
was changed.

## Verification

- Before the fix, all five new offline correction cases failed, and the exact “Change.”
  live-model webhook case failed by repeating `confirm_phone`.
- After the fix: 237 offline workspace/B2B tests passed; 23 opt-in live tests skipped
  in the offline run. Ruff lint/format and whitespace checks passed.
- All seven opt-in phone-model cases passed with reasoning disabled. Four new cases
  cover “Change.”, “Change it.”, “That's wrong.” and “Please change the callback number.”
- Two additional exact “Change.” runs passed after the readback adjustment, including
  assertions that only ten digits are spoken. This gives three post-fix successes for
  that exact correction, rather than a broad reliability-rate claim.
- Regression checks cover retained booking details, fresh number confirmation, no write
  before booking approval, storage of the corrected number, and preservation of appointment
  change intent outside the standalone phone correction command.
- Separate readback tests failed before the country-code adjustment and passed afterward,
  including message readback and normalized stored values.

Live tests used invented caller data through a local FastAPI test client and the real
non-reasoning model, with a fake calendar. They placed no telephone calls, changed no real
calendar and replayed no private caller speech to an external webhook. A fresh telephone
listening test remains useful; missing final speech callbacks are a separate unresolved item.
