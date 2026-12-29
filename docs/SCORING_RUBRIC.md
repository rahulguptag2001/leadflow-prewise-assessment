# Evidence-based scoring rubric

| Signal | Points | Requirement |
|---|---:|---|
| Service fit | 35 | Explicit enquiry for software, AI, website, analytics or integration services |
| Budget | 25 | Approved or committed amount/budget, not a request for prices |
| Timeline | 20 | Explicit immediate intent or start within 30 days |
| Decision authority | 20 | Explicit authority to approve or sign |

Hot ≥80, Warm 35–79, Cold <35 or explicitly outside the service scope.
For example, in-scope + committed budget + urgent timeline = 80 even if the
decision maker is unknown: this protects hot-lead recall. The service-fit
signal dominates, and explicit out-of-scope leads cannot be hot. Unknown
fields earn zero. The 80 threshold is a documented initial hypothesis, not
calibrated against business outcomes.

The LLM extracts exact supporting spans and controlled categorical signals.
Pydantic validates the result; the application verifies the spans appear in
the enquiry, strips unsupported facts, and computes score in code. It does
not blindly accept a user-provided score. Confidence comes from the model
and is capped at 0.59 when fit is unknown or no contact is present;
below 0.65 triggers human review and, if contactable and not sensitive,
one clarification. Scores remain conservative while awaiting a reply.

Sensitive, opt-out and prompt-injection flags override scoring routes.
A recognized opt-out stops all new messages. A sensitive or manipulation
case creates a human review without an outbound reply. Hot leads receive
simulated slot/platform choices; Warm leads receive approved follow-up
templates with questions based on the missing data; Cold leads are parked.

Limitations: evidence presence does not prove semantic entailment; a wrong
classification can still be based on a real quote. Model confidence is
uncalibrated. Production calibration requires human-labeled outcomes,
threshold tuning and independent validation.
