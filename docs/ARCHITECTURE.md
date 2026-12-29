# Architecture and workflow

```mermaid
flowchart TD
  I[Instagram simulator] --> N[Normalize and validate]
  W[Website simulator] --> N
  N --> C[(SQLite CRM capture and identity keys)]
  N -->|invalid input| Reject[422 response]
  C -->|repeat| D[Return stored result; no new action]
  C -->|identity conflict| E[(Error queue)]
  C --> G{Deterministic guardrail scan}
  G -->|opt-out| O[Terminal opt-out]
  G -->|sensitive or injection| H[Human review]
  G -->|ordinary enquiry| Q[OpenAI qualification agent]
  Q --> V[Pydantic and evidence verification]
  V -->|malformed or timeout| R[Bounded retry and repair]
  R -->|exhausted| E
  E --> H
  V -->|valid| S[Deterministic scoring]
  S --> T{Confidence and route}
  T -->|low confidence| L[One clarification and pending review]
  T -->|hot| B[Simulated Teams or Meet slot selection]
  B -->|explicit slot response| M[(Simulated meeting record)]
  T -->|warm| F[Approved personalized template]
  T -->|cold| P[Park]
  O --> A[Atomic status and audit transaction]
  H --> A
  L --> A
  M --> A
  F --> A
  P --> A
  A --> X[(SQLite simulated outbox and activity history)]
```

The prototype deliberately uses a small Python state machine instead of
introducing LangGraph as a runtime dependency: the flow has few predictable
branches, typed model boundaries, and a transaction-backed CRM. The LLM only
interprets natural-language enquiries; it does not write to the CRM, assign
scores, choose arbitrary tools or send messages. Pydantic, templates, and
the deterministic policy reduce the blast radius of bad outputs.

Source adapters isolate Instagram/web payload contracts. Identity matching
uses exact normalized email/phone or channel-specific ID; ambiguous conflicts
are queued. A source/event unique key handles retries; a same-message
cross-channel match suppresses duplicate follow-ups within 24 hours.
The outbox is a local simulator, not a provider integration. SQLite commit
retries cover transient DB/outbox write failures; a provider-specific retry
worker, scheduling and webhooks would be needed for real delivery.

An early scan catches obvious opt-outs, sensitive language and injection;
the LLM can also flag such cases. No model-written action text is sent.
Synthetic data only; logs mask email/phone patterns but production would
need comprehensive PII detection, consent checks, encryption and retention.
