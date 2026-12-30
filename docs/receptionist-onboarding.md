# Receptionist customer onboarding

Planning baseline: December 29, 2026. This is the proposed onboarding process;
document ingestion, interview transcription, and owner voice acceptance testing
are not yet implemented as a production workflow.

## 1. Collect existing material

Ask the business owner or their designated representative to email any existing
written documentation and links to online information: service descriptions,
prices, hours, FAQs, booking rules, cancellation policies, and staff instructions.
Use what they have; existing documentation is helpful but is not a prerequisite.
Read the supplied material before the interview so questions can focus on gaps,
ambiguities, and exceptions. Keep the source of each policy available for review.

## 2. Interview the business

Initially, a representative of our company can conduct the interview, record it
with the participant's permission, and transcribe it. An onboarding agent may
conduct the interview later; automated interviewing is not required to start.

Confirm the collected material and fill in missing business facts, policies,
supported tasks, booking rules, transfer destinations and availability, and
message recipients. If written material and interview answers conflict, ask the
owner or designated representative to resolve the conflict before using that rule.

Include this explicit question:

> Are there any tricky bits, exceptions, or gotchas the receptionist should be
> aware of—things a new employee commonly gets wrong?

Ask for concrete examples and the correct response. Useful follow-ups include:

- When does the usual rule not apply?
- What should the agent never promise or decide on its own?
- When should it get a person involved, and what should happen if nobody answers?
- What do callers often misunderstand or ask that is difficult to answer?

Turn these examples into explicit policies and test scenarios. Record unanswered
questions for follow-up; do not invent business policy to fill gaps.

## 3. Build the customer's agent

Use the documents and confirmed interview transcript to create the business
knowledge, agent instructions, and supported workflow configuration. Keep a
reviewable policy reference alongside the configuration, including exceptions
and when to transfer or take a message.

Prepare a written acceptance test with questions, caller scenarios, and expected
answers or actions. Cover routine requests, the interview's gotchas, requests
outside the agent's authority, and questions whose answers are unknown. Ask the
owner to contribute questions as well.

## 4. Have the owner interview and approve the agent

Before going live, the business owner or their designated representative must
test the configured agent directly. They ask the written-test questions and
their own follow-up questions, and hear the agent itself give its answers. A
policy summary or transcript review alone does not replace this step.

Capture incorrect answers, missing exceptions, and unclear responses. Correct
the policy or configuration, then repeat affected questions and scenarios.
Verify supported actions with test calls as well, including unanswered transfers
and message fallback; spoken policy answers alone do not verify integrations.

Do not go live until the owner or designated representative approves the tested
agent and launch-blocking issues are resolved. Record who approved it, when,
the configuration version, and the test results. Changes to approved policies
must update the reference, configuration, and affected tests together; material
changes require renewed acceptance of the affected behavior before release.

Standard onboarding remains bounded to one business and supported workflows,
within the spending and setup assumptions in
[receptionist packages and cost assumptions](receptionist-pricing.md).
