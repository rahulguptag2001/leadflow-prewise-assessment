# Reflection — draft to review after running live evaluation

The prototype prioritizes predictable control flow over autonomous tool
execution. An LLM extracts natural-language facts while conventional code
enforces status, scoring, messages and persistence. This makes the audit
trail and safety decisions easier to explain.

The prototype uses simulated social inputs, messages and consultation
slots, a local SQLite database and a lightweight regex guardrail. Production
would need authenticated webhooks, an actual CRM/outbox delivery worker,
calendar availability/invitations, comprehensive PII redaction, encryption,
access controls, consent and retention, monitoring and an on-call process.
Identity resolution is deliberately precise but will miss people without
a matching identifier. Evidence-span validation reduces invented data
but does not guarantee semantic correctness. More ambiguous examples and
multi-turn context evaluation are needed.

Cost and latency depend on the selected model and retries. Run the live
evaluation, document actual numbers from reports, compare prompt variants,
review failure cases and explicitly justify the final choice before
submitting. Never invent metrics or claim that unit test fixtures were
OpenAI outputs.

Next: evaluate against independently labeled business leads, calibrate
confidence and thresholds, add durable retry/backoff for real providers,
validate privacy controls and implement a human-feedback loop.
