# Same-model reasoning comparison

One trial per case/effort; original model, prompt, schema, and scenario inputs.
Only reasoning_effort changes in matched opening requests. Both arms retain the
512-token completion cap, 15-second request timeout, and no automatic retries.
Continued requests depend on prior answers; divergent call paths have different inputs.

| Case | Effort | Business checks | Model requests | Reasoning tokens | Cost estimate | Inference ms |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| FRESH-18 | none | PASS | 2 | 0 | $0.00012728 | 4241.507 |
| FRESH-18 | low | PASS | 2 | 207 | $0.00038384 | 4185.985 |
| FRESH-21 | low | PASS | 1 | 124 | $0.00013204 | 2198.679 |
| FRESH-21 | none | PASS | 1 | 0 | $0.00006065 | 1033.419 |

Matched opening request equality: {"FRESH-18": true, "FRESH-21": true}.
Resolved models: gpt-6-luna.

Business scores retain original functional, permission, identity, and write checks.
The original combined zero-reasoning/no-tools assertion is replaced only for this
experiment by separate no-tools and assigned-effort checks. Raw original scores
are also saved. Reasoning output never authorizes actions directly.

Reasoning token counts are measured; internal reasoning text is not collected.
Costs are reported-usage estimates, not invoices. One sample per setting does not
establish necessity, reliability, or causation. Truncations/timeouts count as failures.

## FRESH-18 / none

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Alex Morgan. Cancel the full detail on Thursday January 7; keep the exterior wash on Wednesday January 6.
- **Structured interpretation:** `{"event": "interpretation", "intent": "cancel", "fields": {"name": "Alex Morgan"}, "lookup": {"date": "2027-01-07", "service_id": "full"}, "affirmative": false, "negative": false, "handoff": null, "message": null, "faq_topics": []}`
- **Receptionist [verify]:** Before discussing or changing any appointment, please complete the one-time-code verification through the on-file phone channel.
- **Receptionist [confirm_cancel]:** Cancel your full appointment on Thursday January 07 at 09:00 AM CST? There is no cancellation fee. Please confirm.
- **Caller:** Yes, only cancel the full detail.
- **Structured interpretation:** `{"event": "interpretation", "intent": "cancel", "fields": {}, "lookup": {"service_id": "full"}, "affirmative": true, "negative": false, "handoff": null, "message": null, "faq_topics": []}`
- **Receptionist [done]:** Your appointment is cancelled.

Failures: None


## FRESH-18 / low

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Alex Morgan. Cancel the full detail on Thursday January 7; keep the exterior wash on Wednesday January 6.
- **Structured interpretation:** `{"event": "interpretation", "intent": "cancel", "fields": {"name": "Alex Morgan"}, "lookup": {"date": "2027-01-07", "service_id": "full"}, "affirmative": false, "negative": false, "handoff": null, "message": null, "faq_topics": []}`
- **Receptionist [verify]:** Before discussing or changing any appointment, please complete the one-time-code verification through the on-file phone channel.
- **Receptionist [confirm_cancel]:** Cancel your full appointment on Thursday January 07 at 09:00 AM CST? There is no cancellation fee. Please confirm.
- **Caller:** Yes, only cancel the full detail.
- **Structured interpretation:** `{"event": "interpretation", "intent": null, "fields": {}, "lookup": {"service_id": "full"}, "affirmative": true, "negative": false, "handoff": null, "message": null, "faq_topics": []}`
- **Receptionist [done]:** Your appointment is cancelled.

Failures: None


## FRESH-21 / low

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** What would I be out the door for a full detail on a minivan, and roughly how long are we talking?
- **Structured interpretation:** `{"event": "interpretation", "intent": "faq", "fields": {"service_id": "full", "vehicle_category": "large"}, "lookup": {}, "affirmative": false, "negative": false, "handoff": null, "message": null, "faq_topics": ["service"]}`
- **Receptionist [done]:** Full detail for that vehicle is $220 final total including tax, estimated 240 minutes. It includes vacuum, wipe accessible surfaces, interior glass, floor mats, hand wash, wheels, exterior glass, protective spray.

Failures: None


## FRESH-21 / none

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** What would I be out the door for a full detail on a minivan, and roughly how long are we talking?
- **Structured interpretation:** `{"event": "interpretation", "intent": "faq", "fields": {"service_id": "full", "vehicle_category": "large"}, "lookup": {}, "affirmative": false, "negative": false, "handoff": null, "message": null, "faq_topics": ["service"]}`
- **Receptionist [done]:** Full detail for that vehicle is $220 final total including tax, estimated 240 minutes. It includes vacuum, wipe accessible surfaces, interior glass, floor mats, hand wash, wheels, exterior glass, protective spray.

Failures: None

