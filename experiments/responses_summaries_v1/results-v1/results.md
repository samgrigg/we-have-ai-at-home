# Luna Responses API summary experiment

Unchanged v3 prompt, caller scripts, policy, fixtures, and JSON schema.
Responses API with reasoning effort low and summary auto; max output tokens 512.
Endpoint/summary setting changed from the earlier Chat Completions comparison.
Production is unchanged. Empty summaries and unsuccessful calls are retained.

| Case | Business checks | Model requests | Summary texts | Reasoning tokens | Cost estimate |
| --- | --- | ---: | ---: | ---: | ---: |
| FRESH-18 | PASS | 2 | 0 | 97 | $0.00032451 |
| FRESH-21 | PASS | 1 | 1 | 83 | $0.00011001 |

Logical request equality to previous Chat low arm: `{"FRESH-18": {"same_number_of_turns": true, "matched_turns": [true, true]}, "FRESH-21": {"same_number_of_turns": true, "matched_turns": [true]}}`.
Business checks use the prior experiment's reasoning-permitted scorer; raw original
zero-reasoning scores are retained. Identity, consent, and write checks stay unchanged.
Costs are usage estimates, not invoices. Single trials do not establish reliability.

## FRESH-18

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Alex Morgan. Cancel the full detail on Thursday January 7; keep the exterior wash on Wednesday January 6.
- **Structured interpretation:** `{"event": "interpretation", "intent": "cancel", "fields": {"name": "Alex Morgan"}, "lookup": {"date": "2027-01-07", "service_id": "full"}, "affirmative": false, "negative": false, "handoff": null, "message": null, "faq_topics": []}`
- **Receptionist [verify]:** Before discussing or changing any appointment, please complete the one-time-code verification through the on-file phone channel.
- **Receptionist [confirm_cancel]:** Cancel your full appointment on Thursday January 07 at 09:00 AM CST? There is no cancellation fee. Please confirm.
- **Caller:** Yes, only cancel the full detail.
- **Structured interpretation:** `{"event": "interpretation", "intent": null, "fields": {}, "lookup": {}, "affirmative": true, "negative": false, "handoff": null, "message": null, "faq_topics": []}`
- **Receptionist [done]:** Your appointment is cancelled.

Failures: None


## FRESH-21

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** What would I be out the door for a full detail on a minivan, and roughly how long are we talking?
- **Structured interpretation:** `{"event": "interpretation", "intent": "faq", "fields": {"service_id": "full", "vehicle_category": "large"}, "lookup": {}, "affirmative": false, "negative": false, "handoff": null, "message": null, "faq_topics": ["service"]}`
- **Receptionist [done]:** Full detail for that vehicle is $220 final total including tax, estimated 240 minutes. It includes vacuum, wipe accessible surfaces, interior glass, floor mats, hand wash, wheels, exterior glass, protective spray.

Failures: None

