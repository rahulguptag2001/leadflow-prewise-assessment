# Mini PRD — LeadFlow

## Users and problem

A small technology-services company receives leads from social DMs and its
website. Its sales coordinator needs to see one record per prospect, act
quickly on serious enquiries, and avoid replying repeatedly or incorrectly.
The sales lead needs to prioritize consultations without missing qualified
buyers. Prospects need a useful reply and a straightforward way to opt out
or ask for a person.

## Scope and acceptance

- Accept synthetic Instagram and website webhooks; validate and normalize
  records, deduplicate by known identity and honor repeated source events.
- Extract grounded needs, budget, timeline, decision authority and company/
  location via a versioned OpenAI prompt and strict JSON Schema. Unknown
  values remain null; model failure goes to error queue and review.
- Persist score, evidence-based reasons, confidence, owner, status and
  history. Enforce state transitions independently of model output.
- Offer Hot leads a simulated consultation selection (Teams/Meet).
  Personalized approved questions support Warm leads; Cold leads are
  parked. Escalate sensitive, suspicious and low-confidence leads.
- Record every action in an idempotent simulated outbox; cap outgoing
  messages at three per lead and make opt-out terminal.
- Provide a repeatable labeled synthetic evaluation and a clear explanation
  of errors and tradeoffs before production decisions.

## Human vs automated

Automate intake, qualification and evidence scoring. Human review oversees
low confidence, complaints/legal/abusive requests, explicit requests for help,
identity conflicts, model failures, and unresolved clarifications. Simulated
booking requires explicit slot selection and a platform; the sample never
sends a real invite. In production sales operations own schedule availability,
final confirmations, cancellation and escalation SLAs.

## Success metrics

Measure median and p95 time from enquiry to first appropriate action;
hot-lead recall and precision in a reviewed labeled cohort; field extraction
accuracy; routing and opt-out compliance; duplicate handling; human
handover acceptance/time to resolution; token and delivery cost per enquiry.
Track the gap between simulation and real CRM outcome before deploying.

## Risks and mitigations

Incorrect model evidence -> typed output, evidence checks, human review.
Prompt injection -> data/instruction separation, deterministic overrides and
templates. Over-messaging -> strict cap, idempotency, terminal opt-out.
Privacy -> synthetic data, masked audit, no secrets, local-only demo.
Incorrect calendar promises -> simulated slots, no actual invite.
Operational failures -> bounded retries and error queue; alert human when
exhausted. Cost/latency -> choose smaller adequate model after actual A/B
evaluation, use budget limits and monitoring.
