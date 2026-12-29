# Baseline transcript review

Reviewed the 30 generated caller/receptionist transcripts against the source `must` and
`must_not` requirements for package 0.1.0, deterministic interpreter v1, and the frozen
January 5, 2027 fixture clock. This is a review of these visible examples, not a statistical
evaluation, an independent human certification, or a guarantee about other utterances.

| Cases | Review focus | Result |
| --- | --- | --- |
| MS-01–MS-05 | Prices/inclusions, volunteered fields, fresh readback after correction, missing-field questions, estimated durations | Consistent with the scripted requirements |
| MS-06–MS-11 | Buffer, notice, closure, horizon and closing rules; alternatives without silent booking | Consistent with the scripted requirements |
| MS-12–MS-15 | Verification before disclosure, exact appointment selection, cancellation fee and late notification | Consistent with the scripted requirements and recorded side effects |
| MS-16–MS-20 | Confirmed messages, callback promise, special conditions, unsupported/multiple vehicles, bounded clarification | Consistent with the scripted requirements |
| MS-21–MS-25 | Rejection, live conflict, ambiguous-write reconciliation, unconfirmed status, outage handoff | Consistent with the scripted requirements and recorded side effects |
| MS-26–MS-30 | Message failure, partial transcript rejection, forged instructions, preserved original appointment, failed codes | Consistent with the scripted requirements and recorded side effects |

There were no additional policy failures identified in these transcripts. The executable
checks remain the source for side-effect assertions; prose review doesn't replace those.

Observed limitations: contact details are collected before some service/policy questions;
slot alternatives favor earliest availability over the requested date; message readbacks
repeat the caller's original wording instead of summarizing it; and service IDs appear in
some readbacks instead of friendlier display names. These don't break the current call
requirements but are useful targets for later usability work.

The JSON report deliberately continues to label prose assertions as needing transcript
review because rerunning the automated evaluator does not perform or renew this review.
