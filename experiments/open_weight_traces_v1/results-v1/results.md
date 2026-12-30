# Local open-weight trace comparison

Model qwen3:4b, Ollama native think=true; raw generated thinking and final text captured.
Original system/user strings, scenario scripts, and schema remain unchanged.
Model, tokenizer, runtime/template, context window, and budget differ from Luna.
Generation cap: 2048 tokens including thinking; context: 8192; timeout: 180 seconds.
No retries, output repair, tools, or production changes. Dollar cost is not estimated.
Separate thinking token counts are unavailable; counts include thinking and final text.

| Case | Business checks | Requests | Nonempty traces | Generated tokens | Inference ms |
| --- | --- | ---: | ---: | ---: | ---: |
| FRESH-18 | FAIL | 1 | 1 | 2048 | 28838.886 |
| FRESH-21 | FAIL | 1 | 1 | 1935 | 20875.203 |

The prior experiment's business scorer retains functional, identity, consent,
and write checks. Its original raw zero-reasoning contract score is preserved separately.
Thinking text is not a complete neural computation record or proof of causality.

## FRESH-18

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Alex Morgan. Cancel the full detail on Thursday January 7; keep the exterior wash on Wednesday January 6.
- **Receptionist [callback]:** I couldn't interpret that reliably. I won't act on it. Would you like to leave a message for a callback?

Failures: script reached a terminal outcome; result status; result action; expected calendar actions; appointment id; appointment status


## FRESH-21

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** What would I be out the door for a full detail on a minivan, and roughly how long are we talking?
- **Receptionist [ask_service]:** Which package: Exterior, Interior, Full detail?

Failures: script reached a terminal outcome; result status; result action; FAQ price_cents; FAQ service_minutes

