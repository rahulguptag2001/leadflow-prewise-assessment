# Reflection — live evaluation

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

The live GPT-6 Luna comparison processed 30 events per prompt, with 28
independent classifications. Both variants achieved 100% classification
and Hot recall on this synthetic set; baseline routing was 100%, v2 96.7%.
Baseline field-extraction was 95%, v2 97.5%. Baseline averaged 1.94 seconds
and an estimated $0.000152 per event; v2 averaged 2.25 seconds and $0.000186.
Baseline is the proposed API default because avoiding unwanted outbound
contacts is more important than this small gain in extraction. The
four-case demonstration uses v2 and shows the real pipeline and simulated
booking. These limited synthetic scores will not generalize automatically.
See [the actual report](../reports/report.md) for failure cases.

Next: evaluate against independently labeled business leads, calibrate
confidence and thresholds, add durable retry/backoff for real providers,
validate privacy controls and implement a human-feedback loop.
