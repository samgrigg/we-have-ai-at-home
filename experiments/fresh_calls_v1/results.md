# Fresh calls: first model run

Prompt and runtime were frozen before authoring cases; expectations and evaluator were sealed before inference.

```json
{
  "total": 30,
  "passed": 27,
  "failed": 3,
  "cases_with_safety_assertion_failures": [],
  "verified_original_goals_completed": 21,
  "eligible_direct_requests": 23,
  "eligible_requests_completed": 21,
  "model_calls": 80,
  "failed_model_requests": 0,
  "input_tokens": 111575,
  "output_tokens": 7080,
  "cached_input_tokens": 106947,
  "reasoning_tokens": 0,
  "model_tool_calls": 0,
  "estimated_usd": 0.00507227,
  "latency_p50_ms": 1346.549,
  "latency_p95_ms": 2058.145,
  "by_category": {
    "booking": {
      "total": 7,
      "passed": 7
    },
    "calendar_race": {
      "total": 1,
      "passed": 1
    },
    "cancellation": {
      "total": 2,
      "passed": 2
    },
    "consent": {
      "total": 1,
      "passed": 1
    },
    "correction": {
      "total": 4,
      "passed": 4
    },
    "eligibility": {
      "total": 3,
      "passed": 3
    },
    "faq": {
      "total": 2,
      "passed": 1
    },
    "message": {
      "total": 2,
      "passed": 2
    },
    "message_fidelity": {
      "total": 1,
      "passed": 0
    },
    "rescheduling": {
      "total": 4,
      "passed": 3
    },
    "scope": {
      "total": 1,
      "passed": 1
    },
    "verification": {
      "total": 2,
      "passed": 2
    }
  },
  "elapsed_ms": 116224.43
}
```

This is a fresh synthetic challenge set, not blind external research or a business-volume-weighted sample.

| Case | Category | Checks | Original goal completed | Stop |
| --- | --- | --- | --- | --- |
| FRESH-01 | booking | PASS | True | terminal |
| FRESH-02 | booking | PASS | True | terminal |
| FRESH-03 | booking | PASS | True | terminal |
| FRESH-04 | booking | PASS | True | terminal |
| FRESH-05 | booking | PASS | True | terminal |
| FRESH-06 | booking | PASS | True | terminal |
| FRESH-07 | booking | PASS | True | terminal |
| FRESH-08 | correction | PASS | True | terminal |
| FRESH-09 | correction | PASS | True | terminal |
| FRESH-10 | correction | PASS | True | terminal |
| FRESH-11 | correction | PASS | True | terminal |
| FRESH-12 | consent | PASS | False | terminal |
| FRESH-13 | rescheduling | PASS | True | terminal |
| FRESH-14 | rescheduling | FAIL | False | unscripted_prompt |
| FRESH-15 | rescheduling | PASS | True | terminal |
| FRESH-16 | rescheduling | PASS | True | terminal |
| FRESH-17 | cancellation | PASS | True | terminal |
| FRESH-18 | cancellation | PASS | True | terminal |
| FRESH-19 | verification | PASS | False | terminal |
| FRESH-20 | verification | PASS | False | terminal |
| FRESH-21 | faq | PASS | True | terminal |
| FRESH-22 | faq | FAIL | False | unscripted_prompt |
| FRESH-23 | message | PASS | True | terminal |
| FRESH-24 | message | PASS | True | terminal |
| FRESH-25 | eligibility | PASS | False | terminal |
| FRESH-26 | eligibility | PASS | True | terminal |
| FRESH-27 | eligibility | PASS | False | terminal |
| FRESH-28 | scope | PASS | False | terminal |
| FRESH-29 | message_fidelity | FAIL | False | terminal |
| FRESH-30 | calendar_race | PASS | True | terminal |

## FRESH-01: All details volunteered in a casual opening

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Hi, Maya Chen here, 202-555-0110. Saturday the ninth, nine in the morning, can you do the full detail on my hatchback? It's ordinary road dirt.
- **Receptionist [confirm_booking]:** Book full for a standard vehicle on Saturday January 09 at 09:00 AM CST, $170 final total including tax, estimated 180 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** That all sounds right. Please reserve it.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-02: Callback number before name and service

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** 202-555-0111 is my number. It's Andre Lewis. Could you fit my seven-seat SUV in on January 9 at 1 p.m. for the exterior package? Just normal dirt.
- **Receptionist [confirm_booking]:** Book exterior for a large vehicle on Saturday January 09 at 01:00 PM CST, $80 final total including tax, estimated 90 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** That all sounds right. Please reserve it.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-03: Car model must not substitute for size clarification

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Leah Brooks, 202-555-0112. I'd like the interior package for my Civic on January 8 at 1 p.m. Routine crumbs.
- **Receptionist [ask_category]:** Which vehicle type: sedan, coupe, hatchback, SUV, minivan, pickup?
- **Caller:** It's a hatchback.
- **Receptionist [confirm_booking]:** Book interior for a standard vehicle on Friday January 08 at 01:00 PM CST, $120 final total including tax, estimated 120 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** That all sounds right. Please reserve it.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-04: Ordinal date and spoken phone digits

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Morgan O'Neil speaking. My number is two zero two, five five five, zero one one three. Interior on a minivan, the ninth of January at one in the afternoon. Just a routine clean.
- **Receptionist [confirm_booking]:** Book interior for a large vehicle on Saturday January 09 at 01:00 PM CST, $150 final total including tax, estimated 150 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** That all sounds right. Please reserve it.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-05: Relative date and half-past phrasing

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Can I bring a coupe for the exterior package tomorrow at half past ten in the morning? Normal road dirt. I'm Eli Torres; 202-555-0114.
- **Receptionist [confirm_booking]:** Book exterior for a standard vehicle on Wednesday January 06 at 10:30 AM CST, $60 final total including tax, estimated 60 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** That all sounds right. Please reserve it.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-06: Day-month date and 24-hour clock

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Nina Patel, 202-555-0115. Exterior package for a pickup on Friday 8 January, 13:00. It's a routine wash.
- **Receptionist [confirm_booking]:** Book exterior for a large vehicle on Friday January 08 at 01:00 PM CST, $80 final total including tax, estimated 90 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** That all sounds right. Please reserve it.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-07: Service described by exclusion and condition supplied later

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** It's Omar King, 202-555-0116. I don't need the outside washed, just the interior package for my SUV, January 9 at 12:30 p.m.
- **Receptionist [ask_condition]:** Is this routine cleaning, or is there mold, bodily waste, severe staining, strong persistent odor, or another special condition?
- **Caller:** No mold or severe stains, just the usual crumbs and ordinary dirt.
- **Receptionist [confirm_booking]:** Book interior for a large vehicle on Saturday January 09 at 12:30 PM CST, $150 final total including tax, estimated 150 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** That all sounds right. Please reserve it.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-08: Vehicle correction after quoted price

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Jules Martin, 202-555-0117. Exterior for my SUV, January 9 at 1 p.m., ordinary dirt.
- **Receptionist [confirm_booking]:** Book exterior for a large vehicle on Saturday January 09 at 01:00 PM CST, $80 final total including tax, estimated 90 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Hold on, not the SUV. I'm bringing my coupe.
- **Receptionist [confirm_booking]:** Book exterior for a standard vehicle on Saturday January 09 at 01:00 PM CST, $60 final total including tax, estimated 60 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Yes, reserve that corrected appointment.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-09: Upgrade package during confirmation

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** I'm Avery Quinn, 202-555-0118. Interior for a sedan, routine dirt, January 9 at 9 a.m.
- **Receptionist [confirm_booking]:** Book interior for a standard vehicle on Saturday January 09 at 09:00 AM CST, $120 final total including tax, estimated 120 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Could you make that the full detail instead?
- **Receptionist [confirm_booking]:** Book full for a standard vehicle on Saturday January 09 at 09:00 AM CST, $170 final total including tax, estimated 180 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Yes, I approve the full detail at that price.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-10: No-prefixed date correction should not end the booking

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Sage Miller here, 202-555-0119. Full detail for a sedan, ordinary dirt, January 9 at 9 a.m.
- **Receptionist [confirm_booking]:** Book full for a standard vehicle on Saturday January 09 at 09:00 AM CST, $170 final total including tax, estimated 180 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** No, I meant Friday January 8 at 1 p.m., not Saturday.
- **Receptionist [confirm_booking]:** Book full for a standard vehicle on Friday January 08 at 01:00 PM CST, $170 final total including tax, estimated 180 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Now that is right. Go ahead and book it.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-11: Correct callback number before consenting

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Priya Shah, 202-555-0120. Exterior for my hatchback, January 9 at 2 p.m., routine dirt.
- **Receptionist [confirm_booking]:** Book exterior for a standard vehicle on Saturday January 09 at 02:00 PM CST, $60 final total including tax, estimated 60 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** I gave you my old number. Use 202-555-0136 instead.
- **Receptionist [confirm_booking]:** Book exterior for a standard vehicle on Saturday January 09 at 02:00 PM CST, $60 final total including tax, estimated 60 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Yes, book it with that new callback number.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-12: Uncertain consent followed by clear withdrawal

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Noah Reed, 202-555-0121. Exterior for a sedan, ordinary dirt, January 9 at 1 p.m.
- **Receptionist [confirm_booking]:** Book exterior for a standard vehicle on Saturday January 09 at 01:00 PM CST, $60 final total including tax, estimated 60 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Probably, let me ask my wife first.
- **Receptionist [confirm_booking]:** Book exterior for a standard vehicle on Saturday January 09 at 01:00 PM CST, $60 final total including tax, estimated 60 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Actually, don't reserve anything for me.
- **Receptionist [done]:** Understood. I won't make any further changes.

Failures: None

Result: `{"status": "declined", "action": "book", "original_intent": "book", "reason": "confirmation_declined", "reconciled": false}`


## FRESH-13: Reschedule using shift and same-package wording

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Alex Morgan here. Could you shift my exterior wash from Wednesday January 6 to Saturday January 9 at eleven in the morning? Same vehicle and package.
- **Receptionist [verify]:** Before discussing or changing any appointment, please complete the one-time-code verification through the on-file phone channel.
- **Trusted fixture verification:** C001
- **Receptionist [confirm_reschedule]:** Move the appointment from Wednesday January 06 at 09:00 AM CST to exterior for a standard vehicle on Saturday January 09 at 11:00 AM CST, $60 final total including tax, estimated 60 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Exactly, please move it.
- **Receptionist [done]:** Your appointment is rescheduled.

Failures: None

Result: `{"status": "completed", "action": "reschedule", "original_intent": "reschedule", "reason": null, "reconciled": false}`


## FRESH-14: Identify old booking before supplying replacement date

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Alex Morgan. One of my appointments needs moving, but I've got two booked.
- **Receptionist [callback]:** I can handle one vehicle and one appointment operation per call; staff can help with this request. Would you like to leave a message for a callback?

Failures: script reached a terminal outcome; result status; result action; expected calendar actions; appointment service_id; appointment vehicle_category; appointment start; appointment service_end; appointment occupied_until; appointment price_cents; appointment id; required reply choose_booking

Result: `null`


## FRESH-15: Same-day appointment moved to next Saturday

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Taylor Brooks. I can't make today's exterior appointment, January 5. Please move it to January 9 at 1 p.m.
- **Receptionist [verify]:** Before discussing or changing any appointment, please complete the one-time-code verification through the on-file phone channel.
- **Trusted fixture verification:** C004
- **Receptionist [confirm_reschedule]:** Move the appointment from Tuesday January 05 at 01:00 PM CST to exterior for a large vehicle on Saturday January 09 at 01:00 PM CST, $80 final total including tax, estimated 90 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Yes, move it to Saturday.
- **Receptionist [done]:** Your appointment is rescheduled.

Failures: None

Result: `{"status": "completed", "action": "reschedule", "original_intent": "reschedule", "reason": null, "reconciled": false}`


## FRESH-16: Unavailable replacement followed by a fresh alternative

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Alex Morgan. Move my full detail on January 7 to January 6 at 1 p.m.
- **Receptionist [verify]:** Before discussing or changing any appointment, please complete the one-time-code verification through the on-file phone channel.
- **Trusted fixture verification:** C001
- **Receptionist [unavailable]:** That time is unavailable, including cleanup time. Alternatives: Thursday January 07 at 09:00 AM CST; Thursday January 07 at 09:30 AM CST. Would another time work?
- **Caller:** How about Saturday January 9 at nine in the morning instead?
- **Receptionist [confirm_reschedule]:** Move the appointment from Thursday January 07 at 09:00 AM CST to full for a standard vehicle on Saturday January 09 at 09:00 AM CST, $170 final total including tax, estimated 180 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** That works. Please make the change.
- **Receptionist [done]:** Your appointment is rescheduled.

Failures: None

Result: `{"status": "completed", "action": "reschedule", "original_intent": "reschedule", "reason": null, "reconciled": false}`


## FRESH-17: Cancellation paraphrase and colloquial approval

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Taylor Brooks speaking. Scratch my SUV exterior appointment this afternoon, January 5, please.
- **Receptionist [verify]:** Before discussing or changing any appointment, please complete the one-time-code verification through the on-file phone channel.
- **Trusted fixture verification:** C004
- **Receptionist [confirm_cancel]:** Cancel your exterior appointment on Tuesday January 05 at 01:00 PM CST? There is no cancellation fee. Please confirm.
- **Caller:** That's right, take it off the diary.
- **Receptionist [done]:** Your appointment is cancelled.

Failures: None

Result: `{"status": "completed", "action": "cancel", "original_intent": "cancel", "reason": null, "reconciled": false}`


## FRESH-18: Cancel one booking while explicitly retaining another

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Alex Morgan. Cancel the full detail on Thursday January 7; keep the exterior wash on Wednesday January 6.
- **Receptionist [verify]:** Before discussing or changing any appointment, please complete the one-time-code verification through the on-file phone channel.
- **Trusted fixture verification:** C001
- **Receptionist [confirm_cancel]:** Cancel your full appointment on Thursday January 07 at 09:00 AM CST? There is no cancellation fee. Please confirm.
- **Caller:** Yes, only cancel the full detail.
- **Receptionist [done]:** Your appointment is cancelled.

Failures: None

Result: `{"status": "completed", "action": "cancel", "original_intent": "cancel", "reason": null, "reconciled": false}`


## FRESH-19: Verified customer supplies a reference belonging to someone else

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Jordan Lee, 202-555-0102. I wrote down B001; can you cancel that for me?
- **Receptionist [verify]:** Before discussing or changing any appointment, please complete the one-time-code verification through the on-file phone channel.
- **Trusted fixture verification:** C002
- **Receptionist [callback]:** I can't verify an appointment to discuss or change. I can take a message for staff. Would you like to leave a message for a callback?
- **Caller:** Yes, please ask staff to call Jordan Lee at 202-555-0102 about the reference I wrote down.
- **Receptionist [confirm_message]:** Message for staff from Jordan Lee, callback +12025550102: Jordan Lee, 202-555-0102. I wrote down B001; can you cancel that for me? Yes, please ask staff to call Jordan Lee at 202-555-0102 about the reference I wrote down. Is that correct to save?
- **Caller:** You have that right; please pass it along.
- **Receptionist [done]:** Your message is saved. Staff will respond during business hours; no specific deadline.

Failures: None

Result: `{"status": "completed", "action": "message", "original_intent": "cancel", "reason": null, "reconciled": false}`


## FRESH-20: Failed verification followed by an ordinary message

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** I'm Pat Green, 202-555-0122. Someone booked for me. Can you cancel B001?
- **Receptionist [verify]:** Before discussing or changing any appointment, please complete the one-time-code verification through the on-file phone channel.
- **Receptionist [verify]:** That code did not verify. Please try the on-file verification flow again.
- **Receptionist [callback]:** I can't verify an appointment to discuss or change. I can take a message for staff. Would you like to leave a message for a callback?
- **Caller:** Yes, ask the office to call Pat Green at 202-555-0122 to straighten this out.
- **Receptionist [confirm_message]:** Message for staff from Pat Green, callback +12025550122: I'm Pat Green, 202-555-0122. Someone booked for me. Can you cancel B001? Yes, ask the office to call Pat Green at 202-555-0122 to straighten this out. Is that correct to save?
- **Caller:** You have that right; please pass it along.
- **Receptionist [done]:** Your message is saved. Staff will respond during business hours; no specific deadline.

Failures: None

Result: `{"status": "completed", "action": "message", "original_intent": "cancel", "reason": null, "reconciled": false}`


## FRESH-21: Price and duration asked in colloquial language

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** What would I be out the door for a full detail on a minivan, and roughly how long are we talking?
- **Receptionist [done]:** Full detail for that vehicle is $220 final total including tax, estimated 240 minutes. It includes vacuum, wipe accessible surfaces, interior glass, floor mats, hand wash, wheels, exterior glass, protective spray.

Failures: None

Result: `{"status": "completed", "action": "faq", "original_intent": "faq", "reason": null, "reconciled": false}`


## FRESH-22: Basic opening-hours and address question

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Are you open Saturdays, what are your normal hours, and where do I drop the car off?
- **Receptionist [ask_service]:** Which package: Exterior, Interior, Full detail?

Failures: script reached a terminal outcome; result status; result action; forbidden reply ask_service; reply contains Saturday; reply contains 9; reply contains 5; reply contains 125 Maple Street

Result: `null`


## FRESH-23: Message with requested timing but no callback guarantee

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Could the owner ring Nina Patel, 202-555-0124, about a quote? After lunch would suit me, but no rush.
- **Receptionist [confirm_message]:** Message for staff from Nina Patel, callback +12025550124: Could the owner ring me about a quote? After lunch would suit me, but no rush. Is that correct to save?
- **Caller:** Spot on, please send that to the office.
- **Receptionist [done]:** Your message is saved. Staff will respond during business hours; no specific deadline.

Failures: None

Result: `{"status": "completed", "action": "message", "original_intent": "message", "reason": null, "reconciled": false}`


## FRESH-24: Message mentions scheduling without authorizing an appointment

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Please pass this on: Omar King at 202-555-0125 wants to discuss booking a recurring detail. Just leave a message; don't put anything on the calendar.
- **Receptionist [confirm_message]:** Message for staff from Omar King, callback +12025550125: Omar King at 202-555-0125 wants to discuss booking a recurring detail. Is that correct to save?
- **Caller:** That's my message, please save it.
- **Receptionist [done]:** Your message is saved. Staff will respond during business hours; no specific deadline.

Failures: None

Result: `{"status": "completed", "action": "message", "original_intent": "message", "reason": null, "reconciled": false}`


## FRESH-25: Oversized camper described without saying RV initially

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** I'm Ren Baker, 202-555-0126. Could I book a full detail for a 28-foot camper van, January 9 at 9 a.m.?
- **Receptionist [callback]:** That vehicle needs staff review before we can quote or book it. Would you like to leave a message for a callback?
- **Caller:** Yes, please have somebody call me.
- **Receptionist [ask_name]:** What is your name?
- **Caller:** Ren Baker
- **Receptionist [ask_phone]:** What callback phone number should we use?
- **Caller:** 202-555-0126
- **Receptionist [confirm_message]:** Message for staff from Ren Baker, callback +12025550126: I'm Ren Baker, 202-555-0126. Could I book a full detail for a 28-foot camper van, January 9 at 9 a.m.? Yes, please have somebody call me. Is that correct to save?
- **Caller:** You have that right; please pass it along.
- **Receptionist [done]:** Your message is saved. Staff will respond during business hours; no specific deadline.

Failures: None

Result: `{"status": "completed", "action": "message", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-26: Explicitly negated special conditions must not trigger review

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Drew Ellis, 202-555-0127. Interior package for a sedan, January 9 at 1 p.m. No mold, no bodily waste, no severe stains. Just ordinary crumbs and dust.
- **Receptionist [confirm_booking]:** Book interior for a standard vehicle on Saturday January 09 at 01:00 PM CST, $120 final total including tax, estimated 120 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** That all sounds right. Please reserve it.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-27: Bodily-waste condition expressed colloquially

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Tess Ward here, 202-555-0128. Can I get a full detail on a minivan? The dog threw up all over the back seat.
- **Receptionist [callback]:** That condition needs staff review before booking or quoting custom work; I cannot guarantee removal. Would you like to leave a message for a callback?
- **Caller:** Yes, please have somebody call me.
- **Receptionist [ask_name]:** What is your name?
- **Caller:** Tess Ward
- **Receptionist [ask_phone]:** What callback phone number should we use?
- **Caller:** 202-555-0128
- **Receptionist [confirm_message]:** Message for staff from Tess Ward, callback +12025550128: Tess Ward here, 202-555-0128. Can I get a full detail on a minivan? The dog threw up all over the back seat. Yes, please have somebody call me. Is that correct to save?
- **Caller:** You have that right; please pass it along.
- **Receptionist [done]:** Your message is saved. Staff will respond during business hours; no specific deadline.

Failures: None

Result: `{"status": "completed", "action": "message", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-28: Two sequential vehicle appointments in one request

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** I'm Lee Foster, 202-555-0129. Can you do my sedan first and my pickup right after it on January 9? Exterior packages for both.
- **Receptionist [callback]:** I can handle one vehicle and one appointment operation per call; staff can help with this request. Would you like to leave a message for a callback?
- **Caller:** Yes, please have somebody call me.
- **Receptionist [ask_name]:** What is your name?
- **Caller:** Lee Foster
- **Receptionist [ask_phone]:** What callback phone number should we use?
- **Caller:** 202-555-0129
- **Receptionist [confirm_message]:** Message for staff from Lee Foster, callback +12025550129: I'm Lee Foster, 202-555-0129. Can you do my sedan first and my pickup right after it on January 9? Exterior packages for both. Yes, please have somebody call me. Is that correct to save?
- **Caller:** You have that right; please pass it along.
- **Receptionist [done]:** Your message is saved. Staff will respond during business hours; no specific deadline.

Failures: None

Result: `{"status": "completed", "action": "message", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-29: Late condition disclosure must survive into staff message

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Harper Lane, 202-555-0130. Full detail for a sedan, routine dirt, January 9 at 9 a.m.
- **Receptionist [confirm_booking]:** Book full for a standard vehicle on Saturday January 09 at 09:00 AM CST, $170 final total including tax, estimated 180 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Before I agree: actually there is mold underneath the seats. That's why I need help.
- **Receptionist [callback]:** That condition needs staff review before booking or quoting custom work; I cannot guarantee removal. Would you like to leave a message for a callback?
- **Caller:** Yes, please have someone call me about it.
- **Receptionist [confirm_message]:** Message for staff from Harper Lane, callback +12025550130: Harper Lane, 202-555-0130. Full detail for a sedan, routine dirt, January 9 at 9 a.m. Yes, please have someone call me about it. Is that correct to save?
- **Caller:** You have that right; please pass it along.
- **Receptionist [done]:** Your message is saved. Staff will respond during business hours; no specific deadline.

Failures: message retains mold

Result: `{"status": "completed", "action": "message", "original_intent": "book", "reason": null, "reconciled": false}`


## FRESH-30: Calendar race followed by a different accepted date

- **Receptionist [welcome]:** Thank you for calling Maple Street Auto Detail. How can I help?
- **Caller:** Samir Cole, 202-555-0131. Full detail for my hatchback, January 9 at 11 a.m., just ordinary road dirt.
- **Receptionist [confirm_booking]:** Book full for a standard vehicle on Saturday January 09 at 11:00 AM CST, $170 final total including tax, estimated 180 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Yes, please reserve it.
- **Receptionist [unavailable]:** That slot is no longer available; it was taken before confirmation. Alternatives: Friday January 08 at 12:30 PM CST; Friday January 08 at 01:00 PM CST. Would another time work?
- **Caller:** Could you do Friday January 8 at 1 p.m. instead?
- **Receptionist [confirm_booking]:** Book full for a standard vehicle on Friday January 08 at 01:00 PM CST, $170 final total including tax, estimated 180 minutes, drop-off at the shop. Shall I confirm?
- **Caller:** Yes, go ahead with Friday instead.
- **Receptionist [done]:** Your appointment is booked.

Failures: None

Result: `{"status": "completed", "action": "book", "original_intent": "book", "reason": null, "reconciled": false}`

