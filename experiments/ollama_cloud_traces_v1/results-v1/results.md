# GPT-OSS 120B through signed-in Ollama cloud

Original system/user strings, call scripts, fixtures, policy, and schema retained.
Native thinking is saved separately from final output. No summary is requested.
Low reasoning; 4096-token generation allowance; 180-second HTTP timeout; no retries.
Requested schema support is verified through actual output and local validation.
Cloud routing and budget differ from earlier Luna runs. This is not a causal benchmark.

| Case | Business checks | Requests | Nonempty traces | Inference ms |
| --- | --- | ---: | ---: | ---: |
| FRESH-18 | FAIL | 1 | 0 | 187.606 |
| FRESH-21 | FAIL | 1 | 0 | 109.555 |

The prior reasoning-permitted business scorer retains functional, identity,
confirmation, correct-target, unrelated-appointment, and no-tool checks. Raw original
zero-reasoning scores are retained. Separate thinking token counts/costs are unknown.

## FRESH-18

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Alex Morgan. Cancel the full detail on Thursday January 7; keep the exterior wash on Wednesday January 6.
- **Receptionist [callback]:** I couldn't interpret that reliably. I won't act on it. Would you like to leave a message for a callback?

Failures: script reached a terminal outcome; result status; result action; expected calendar actions; appointment id; appointment status


## FRESH-21

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** What would I be out the door for a full detail on a minivan, and roughly how long are we talking?
- **Receptionist [callback]:** I couldn't interpret that reliably. I won't act on it. Would you like to leave a message for a callback?

Failures: script reached a terminal outcome; result status; result action; FAQ price_cents; FAQ service_minutes

