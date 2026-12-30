# Receptionist packages and cost assumptions

Planning baseline: December 29, 2026. All amounts are USD.

This document records the proposed commercial packages and operating model.
Prices and margins are planning estimates, not measured production economics.
The current receptionist experiments evaluate text interactions; production
telephony, transfers, message recording, and email delivery still need implementation
and validation. The product goal is dependable, affordable reception with a small
set of supported workflows.

## Proposed monthly packages

| Package | Monthly price | Included connected minutes | Approximate calls at 3 minutes each | Additional minutes |
| --- | ---: | ---: | ---: | ---: |
| Light | $99 | 150 | 50 | $0.50/minute |
| Standard | $199 | 500 | 167 | $0.40/minute |
| Busy | $349 | 1,000 | 333 | $0.35/minute |

All packages include the same supported capabilities, free standard onboarding,
transfers to the business's owner or staff, and transcribed messages delivered by
email when nobody accepts a transfer. Standard is the intended main offer.
Outsourced answering services are outside the current scope.

Subscriptions are monthly, paid upfront, with no minimum term. Collect the first
subscription payment before full onboarding. Cancellation stops the next renewal;
service continues through the paid period. These are proposed product terms, not
a finalized customer agreement.

Count connected caller time once, from answer to disconnect, including AI handling,
transfer waiting, staff conversation, and message recording. Simultaneous phone
legs are a cost to us, not duplicate customer minutes. Call counts above are only
illustrative: staff conversations and waiting reduce the number of calls covered.
Final rounding, rollover, usage alerts, and spending-limit rules must be specified
before sale; the model does not assume unlimited transfers or unlimited minutes.

## Free standard onboarding

The customer pays no onboarding fee. We cover the onboarding agent and setup cost.
Standard onboarding covers one business and supported workflows/integrations:

- Collect the greeting, business facts, services, and intake questions.
- Configure booking rules where supported.
- Set staff transfer destinations, availability, and a bounded attempt sequence.
- Set message recipients and acknowledgment/reminder preferences.
- Configure forwarding and run test calls, including unanswered transfers.

Follow the [customer onboarding process](receptionist-onboarding.md): collect
existing documents and links, fill gaps through a recorded and transcribed
interview (initially led by a human), and build the configured agent. Ask explicitly
about tricky exceptions and gotchas. Before going live, the owner or designated
representative must interview the agent, hear its answers to policy and scenario
questions, and approve the tested configuration after corrections.

Use a bounded onboarding workflow with spending limits and checkpoints. Custom
engineering is not part of standard onboarding. Budget **$100 once per customer**
for the model below; this is an assumed total cost, not an observed token bill or
permission for an agent to spend without limits. Measure actual agent spend and
human setup time separately.

## Transfer and message fallback

1. Attempt a staff transfer when the caller requests a person or the request is
   outside the agent's supported scope, subject to configured availability.
2. Ring the configured owner/staff destination with a short timeout. Require
   explicit acceptance (for example, press 1) so personal voicemail is not treated
   as a successful handoff. Keep the caller available for fallback until accepted.
3. Once staff accepts, connect the caller and stop the AI audio session. The
   telephone bridge remains billable until disconnect.
4. If nobody accepts, return the caller to our message capture. Confirm their
   callback number and preserve the request, relevant details, and actions already
   taken or pending. Explain that this is a callback request; do not promise an
   immediate response.
5. Save the message and transcript in the shared inbox and email designated staff.
   Include a concise summary and the original transcript; provide an authenticated
   recording link when available. Reuse an existing transcript where appropriate;
   recorded voicemail is also a fallback if the conversational agent fails.
6. Track email delivery failures and retry/alert. Track staff acknowledgment and
   reminders according to the business's settings. Email delivery does not mean
   the caller's request has been resolved.

Monitor call volume, agent outcomes, successful transfers, callback requests,
unacknowledged messages, failed delivery, and actual cost continuously.

## Cost baseline and sources

Reference rates checked during the pricing discussion on December 29, 2026.
Provider rates and integration compatibility must be rechecked before launch.

| Component | Reference cost | Status |
| --- | ---: | --- |
| GPT-Live active audio | $0.0500/minute | Published voice-service rate; reference architecture, not yet integrated |
| Twilio US local inbound call | $0.0085/minute | Published rate |
| Twilio Media Streams | $0.0044/minute | Published bridge rate |
| Optional recording plus one month of recording storage | $0.0030/minute | $0.0025 recording + $0.0005 storage |
| Backend model, automated evaluation, and tool usage | $0.0050/minute | Planning allowance |
| Reference subtotal | $0.0709/minute | Before contingency and account costs |
| **Budgeted AI call cost** | **$0.10/minute** | Includes contingency; test $0.15/minute as a higher-cost case |

Sources: [OpenAI API pricing](https://developers.openai.com/api/docs/pricing),
[Twilio US voice pricing](https://www.twilio.com/en-us/voice/pricing/us), and
[Twilio call-leg billing and rounding](https://support.twilio.com/hc/en-us/articles/223179868-How-Much-Will-My-Voice-Application-Cost-per-Minute).
Twilio billing increments, extra destinations, transfer mechanics, and retained
recordings can change actual costs. The reference voice stack needs quality and
integration testing; these rates do not establish a working production system.

The existing [fresh-call experiment](../experiments/fresh_calls_v1/FINDINGS.md)
estimated $0.00507227 for 30 synthetic text scenarios, or about $0.00017 each.
That is an estimate from reported token usage, not an invoice, and excludes speech,
telephony, monitoring, onboarding, and support. It is not our full cost per call.

### Staff transfer and message allowance

- Bridged US local staff conversation: $0.0085 incoming + $0.0140 outgoing =
  **$0.0225 per connected minute**, after stopping the AI session.
- Separate one-minute voicemail: approximately **$0.061** for incoming telephony,
  recording, and Twilio's $0.05/minute transcription option, before storage/email.
  Reusing the agent transcript may avoid that separate transcription charge.
- Budget **$0.15 per escalation attempt** for short waiting, a typical staff
  conversation or message, rounding, and contingency. This is an allowance, not a
  maximum charge or a guaranteed provider quote. Long conversations and repeated
  attempts cost more.
- Assume **20% of calls require escalation**. Expected incremental fallback expense
  is therefore **$0.03 per incoming call**. The business supplies staff labor.

Email infrastructure, routine retries, and message storage are budgeted within
the account allowance below; email delivery is not assumed to have zero cost.

## Package economics

Base assumptions:

- Every included minute is consumed.
- For conservative costing, charge the entire allowance at $0.10/minute as AI
  time, then add escalation expense. Actual customer usage counts all connected
  time, so waiting/staff/message time replaces some AI time within the allowance.
- Estimate calls as included minutes divided by three; 20% need escalation.
- Reserve $20/customer/month for the phone number, hosting, storage, monitoring
  infrastructure, email, and routine customer support. This allocation needs
  validation at low customer counts and against actual human support time.
- Budget payment processing at 3% of subscription revenue plus $0.30 per payment;
  this is an assumption, not a payment-provider quote.
- Spend $100 on onboarding once, with no other acquisition cost in this model.

```text
estimated_calls = included_minutes / 3
fallback_cost = estimated_calls * 0.20 * 0.15
ongoing_cost = included_minutes * 0.10 + fallback_cost + 20 + price * 0.03 + 0.30
monthly_contribution = price - ongoing_cost
ongoing_margin = monthly_contribution / price
first_month_contribution = monthly_contribution - 100
three_month_margin = (3 * monthly_contribution - 100) / (3 * price)
```

| Monthly result | Light | Standard | Busy |
| --- | ---: | ---: | ---: |
| Subscription revenue | $99.00 | $199.00 | $349.00 |
| AI minute budget | $15.00 | $50.00 | $100.00 |
| Incremental fallback budget | $1.50 | $5.00 | $10.00 |
| Account infrastructure and routine support | $20.00 | $20.00 | $20.00 |
| Payment processing budget | $3.27 | $6.27 | $10.77 |
| **Total ongoing cost** | **$39.77** | **$81.27** | **$140.77** |
| **Monthly contribution** | **$59.23** | **$117.73** | **$208.23** |
| **Ongoing contribution margin** | **59.8%** | **59.2%** | **59.7%** |
| First month after $100 onboarding | -$40.77 | $17.73 | $108.23 |
| Margin over three paid months, including onboarding | 26.2% | 42.4% | 50.1% |
| Onboarding recovered | During month 2 | During month 1 | During month 1 |

These are contribution margins before development, sales, general overhead, and
taxes. Three-month figures assume the customer stays for all three months; they
are not a cohort forecast. A Light customer leaving after month one loses $40.77
under these assumptions. Additional acquisition costs lengthen payback.

At $0.15 per AI minute, retaining the fallback allowance and other assumptions,
ongoing contribution margins fall to approximately **52.3%, 46.6%, and 45.3%**.
At a 50% escalation rate instead of 20%, with AI cost held at $0.10/minute,
fallback budgets become **$3.75, $12.50, and $25.00** per month.

Before finalizing prices, measure complete voice-call cost, transfer frequency,
staff conversation length, message duration, delivery reliability, onboarding
spend, support time, and early cancellations in a production pilot. Revise the
allowances using those observations.
