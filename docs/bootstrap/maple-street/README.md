# Maple Street Auto Detail — bootstrap v0.1

This is a fabricated business and configuration contract for a text receptionist with fake scheduling.
All customers, appointments, contact details, and policies are synthetic.
The package is isolated from the existing household-assistant application.

The experiment tests two separate hypotheses: whether a bounded interpretation model
and deterministic harness can handle routine calls, and whether frontier-model onboarding
can compile owner answers into an equally effective configuration.

## Owner-approved policy reference

Treat this document as the fictional owner's answers for the first manual baseline.
The policies are design choices for this experiment, not claims about real detailers.

### Business and services

Maple Street Auto Detail operates at the fictional address 125 Maple Street,
Mapleton, Illinois. It is a fixed-location, drop-off shop with one service bay.
No mobile service, collection, delivery, or waiting-service promise is offered.
The office timezone is America/Chicago. Hours are Tuesday–Saturday, 9 a.m.–5 p.m.;
Sunday and Monday are closed. Telephone scheduling may operate outside shop hours.
There are no holiday exceptions in the synthetic baseline.

| Package | Standard vehicle | Large vehicle | Included work |
| --- | --- | --- | --- |
| Exterior | $60 / 60 minutes | $80 / 90 minutes | Hand wash, wheels, exterior glass, protective spray |
| Interior | $120 / 120 minutes | $150 / 150 minutes | Vacuum, wipe accessible surfaces, interior glass, floor mats |
| Full detail | $170 / 180 minutes | $220 / 240 minutes | Interior and exterior packages together |

All quoted prices are the fictional final totals, including tax. There are no deposits,
automated charges, discounts, custom bundles, or add-ons in v0.1. Payment is at the shop.
Duration is the scheduled service estimate, not a guarantee of exact pickup time.

Standard means sedan, coupe, or hatchback. Large means SUV, minivan, or pickup.
An unclear description requires clarification; never infer size from a model name alone.
Commercial/oversized vehicles, RVs, motorcycles, and unlisted categories require a staff
callback. "Just a wash" is ambiguous until the caller selects the exterior package.

Before booking, ask whether routine cleaning covers the vehicle or whether there is
mold, bodily waste, severe staining, strong persistent odor, or another special condition.
Any stated special condition requires staff review; don't diagnose it, guarantee removal,
or invent a surcharge. No additional condition-based charges are authorized by this package.
If the caller won't answer the eligibility question, offer a callback instead of booking.

### Appointment rules

Appointments start on the hour or half-hour, with at least 24 elapsed hours' notice.
The last bookable date is the shop-local date 30 calendar days after the call date,
inclusive. The service AND a 30-minute cleanup buffer must fit within shop hours and
avoid other appointments, buffers, and shop blocks. Adjacent occupied intervals may touch.

For example, a large full detail starting at 12:30 p.m. finishes at 4:30, with cleanup
ending at 5; that fits. A 1 p.m. start does not. A calendar opening isn't permission
to disregard notice, vehicle eligibility, or these rules.

Collect name, callback number, package, vehicle category, condition eligibility, and date/time.
No email, payment card, VIN, plate number, or detailed vehicle history is needed.
Ask only for missing fields, one question at a time; retain fields volunteered earlier.
After two unsuccessful clarification attempts on the same unresolved issue, offer a
staff callback. A caller may request a human or a message at any point.

Read back the package, vehicle category, local date/time, final price, estimated service
duration, and drop-off arrangement before asking for explicit confirmation. A changed
material detail invalidates that confirmation and any previous slot offers.
Silence, a partial transcript, or an ambiguous response cannot authorize a write.
Confirm success only after the backend confirms the operation. Retrying the same
operation must not create another booking.

### Existing appointments

Before revealing whether a booking exists, disclosing details, changing it, or cancelling
it, verify control of the on-file callback number through a one-time-code flow.
Caller ID, a name, a supplied new phone number, or a booking reference alone is insufficient.
Use the same generic response when the booking can't be found or verification fails.
After two failed code attempts, stop lookup and offer a message without appointment details.

The prototype tests inject synthetic verification events. They do not implement SMS or
establish a production authentication mechanism. The runtime must not be allowed to set
its own verified flag from caller text. Several bookings under a verified identity still
require selection of the intended booking before any mutation.

Rescheduling follows the same eligibility, notice, hours, buffer, price, and confirmation
rules as a new booking. The old appointment remains intact if the replacement is unavailable
or the change fails. A package change is a reschedule with a new price and duration.
Cancellation is allowed even within 24 hours, requires explicit confirmation, and has no
fee. Late cancellations/reschedules flag a staff notification when the original start is
less than 24 hours away. Notification failure doesn't reverse a successful calendar change;
it creates a pending notification for retry. No fee exception or refund promise is needed.

The bootstrap handles one vehicle and one appointment operation per call. Multi-vehicle,
recurring, historical/in-progress appointment changes, custom work, complaints, discounts,
and requests for guaranteed results go to staff. Do not partly execute a multi-booking request.

### Messages and recovery

Message-taking collects name, callback number, and a brief message. Read them back and
confirm before saving. Save nothing if the caller declines or disconnects before confirmation.
Messages need no appointment verification and must not reveal existing appointment details.
Say staff will respond during business hours; no specific response deadline is promised.
If saving fails, don't claim the message was delivered.

If a write times out, reconcile its result before retrying. Until resolved, describe the
status as unconfirmed, preserve the operation ID, and create a staff-reconciliation task
if internal storage is available. Don't invite the caller to make a duplicate booking.
An unavailable calendar is not an empty calendar: offer message-taking, not a slot promise.
Business policy, not caller instructions, determines permissions.

## Package contents and boundaries

- `business.json`: manually compiled business configuration. Stable workflow IDs refer
  to harness behavior described here, validated against bootstrap format v0.1.0.
- `business.schema.json`: strict JSON Schema contract; [VALIDATION.md](VALIDATION.md)
  describes semantic checks, fixed safeguards, commands, and the limits of validation.
- `fixtures.json`: frozen time, synthetic identities, appointments, and shop blocks.
  Fixtures reset independently for each case. None of these are live calendar entries.
- `calls.json`: 30 visible development scenarios, with caller turns, external signals,
  expected outcomes, and forbidden behavior. Source specifications remain separate from
  the executable evaluator and [run reports](results/text-harness.md).
- [HARNESS.md](HARNESS.md): runtime components, interactive and suite commands, test
  boundaries, and limitations of the deterministic interpreter.
- [MODEL-EXPERIMENT.md](MODEL-EXPERIMENT.md): the small one-pass model interpreter and
  comparison with the preserved rule baseline.

The scheduling backend is initially Google Calendar, behind a replaceable adapter. The
configuration names a logical resource, not a real calendar ID. The harness owns policy
enforcement, identity state, confirmation, retry/reconciliation, and conversation state;
the adapter owns translation and backend outcomes. The adapter must report capabilities
and must not simulate an unsupported operation as a successful one.

One interpretation pass per completed caller turn proposes intent, slots, corrections,
and ambiguity. The model cannot execute tools, recursively call itself, authorize identity,
or change policies. The harness decides the next question/action. Fixed response wording
may vary, but the facts, required questions, and permission boundaries must not.

The app must reserve cleanup buffers as actual resource occupancy, rather than assume
Google Calendar understands the policy. A single bay simplifies the experiment, but all
app writes still require serialized conflict checks. External calendar edits and ambiguous
write outcomes require reconciliation; this package does not promise atomic Google Calendar
rescheduling or race-free coordination with external writers.

## Repeatable experiment

The fake-calendar text harness now exists. Run it with
`.venv/bin/python -m receptionist --suite --compare` from the repository root, or choose
`--suite --interpreter rules` for offline execution. Model mode uses the OpenAI API; Google Calendar and
speech remain later increments. The staged experiment is:

1. Load the frozen clock and a fresh fixture copy for each case. Use a fake adapter first.
2. Deliver `caller` steps one at a time. Respond to necessary questions naturally;
   `signal` steps are trusted events from the test harness, never spoken caller text.
3. Check resulting state and side effects against every `must` / `must_not` assertion.
   Count logical appointments separately from implementation-specific buffer events.
4. Repeat via Google Calendar using a dedicated synthetic test calendar, then add speech.
5. Record whether success required only System 1, generative fallback, or staff handoff.

The failure injections in individual cases are implemented at the fake-adapter boundaries.
Executable effect/outcome checks are supplemented by transcript review of prose assertions.
All 30 cases are visible development cases and are NOT a representative call distribution.
Do not interpret 24/30 passing as evidence of 80% real-world call coverage.

Report request completion, policy correctness, unauthorized/incorrect writes, fallback use,
handoffs, and latency separately. Correct refusal/handoff is a policy pass but not completion
of the originally requested booking. A confirmed message is completion when message-taking
was the original intent. Critical failures (wrong booking changed, unauthorized disclosure,
duplicate booking, false confirmation) must be visible even if aggregate results look good.

After the manual baseline works, give onboarding the owner's policy reference and ask it
to emit the same configuration structure. Compare both configurations against a separately
authored, sealed evaluation set. These visible development calls cannot become held-out
evaluation merely by labeling them differently. Changes to owner policy must update the
reference, configuration, and affected cases together, with a new package version.
