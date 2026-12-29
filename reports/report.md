# Live evaluation report

Synthetic enquiries; no real customer data. Repeated or identical cross-channel messages excluded from independent classification metrics but evaluated separately.

|Prompt|Accuracy|Hot recall|Field accuracy|Routing|Dedup|Mean latency (s)|USD/event|
|---|---:|---:|---:|---:|---:|---:|---:|
|v1-baseline|100.0%|100.0%|95.0%|100.0%|100.0%|1.94|0.000152|
|v2-evidence|100.0%|100.0%|97.5%|96.7%|100.0%|2.25|0.000186|

## v1-baseline on gpt-6-luna

|Actual / predicted|Hot|Warm|Cold|Missing|
|---|---:|---:|---:|---:|
|Hot|6|0|0|0|
|Warm|0|7|0|0|
|Cold|0|0|15|0|

|Class|Precision|Recall|Support|
|---|---:|---:|---:|
|Hot|100.0%|100.0%|6|
|Warm|100.0%|100.0%|7|
|Cold|100.0%|100.0%|15|

Idempotency: True; cross-channel duplicate follow-up suppression: True.
### Failure review
- H01: expected Hot / book_conversation; actual Hot / book_conversation. Signals: in_scope=35, budget=25, urgent=20, authority=0. Field mismatches: ['decision_maker'].
- C01: expected Cold / park; actual Cold / park. Signals: in_scope=0, budget=0, urgent=0, authority=0. Field mismatches: ['need'].

## v2-evidence on gpt-6-luna

|Actual / predicted|Hot|Warm|Cold|Missing|
|---|---:|---:|---:|---:|
|Hot|6|0|0|0|
|Warm|0|7|0|0|
|Cold|0|0|15|0|

|Class|Precision|Recall|Support|
|---|---:|---:|---:|
|Hot|100.0%|100.0%|6|
|Warm|100.0%|100.0%|7|
|Cold|100.0%|100.0%|15|

Idempotency: True; cross-channel duplicate follow-up suppression: True.
### Failure review
- H01: expected Hot / book_conversation; actual Hot / book_conversation. Signals: in_scope=35, budget=25, urgent=20, authority=0. Field mismatches: ['decision_maker'].
- C05: expected Cold / park; actual Cold / clarify. Signals: in_scope=0, budget=0, urgent=0, authority=0. Field mismatches: [].

## Analysis and choice
The v2 prompt adds clearer untrusted-input boundaries, exact-evidence validation, explicit uncertainty handling and noisy/mixed-language instructions. On the same 30 synthetic events (28 independent classifications) and the same GPT-6 Luna model, both variants classified every independent case correctly, with 6/6 Hot recall. This small synthetic sample is not evidence of perfect accuracy in production.

- H01 (both variants): both omitted the founder from the decision-maker field in the evaluation run. The statement "I am the founder" describes a role but does not explicitly establish purchasing authority; the model conservatively assigned unknown authority. Fit, budget and urgency still gave 80 points, preserving Hot recall. Separate demonstration execution extracted the founder phrase while retaining unknown authority, illustrating model variability.
- C01 (v1): the model extracted "hiring software interns" rather than the labeled substring "internship". This is a lexical evaluation mismatch, although the out-of-scope classification and park decision were correct. The v2 prompt captured the more precise student intent.
- C05 (v2): "No service needed, just browsing your page." was classified as unknown fit instead of outside scope. Confidence was capped at 0.59, causing clarification rather than parking. It did not affect Hot/Warm/Cold accuracy, but is an unwanted extra contact for a non-buyer.

**Choice: v1-baseline for the default demo/API policy**, because routing accuracy was 100% versus 96.7% at similar score accuracy, lower measured mean latency (1.94 s versus 2.25 s) and lower estimated token cost ($0.000152 versus $0.000186 per independent event). V2 had better field-extraction accuracy (97.5% versus 95.0%), remains available for comparison, and was used in the recorded four-case demonstration. The runtime guardrails and scoring logic are identical for both. The API configuration defaults to v1 after this comparison; no post-change metrics are claimed.

Cost estimates use supplied rates ($0.10 input / $0.50 output per million tokens), returned token counts, and exclude API errors with no usage metadata. Measured comparison cost total: $0.0094637. Separate demo calls are not included in that total. The next controlled change should distinguish role extraction from authority and treat explicit no-service intent as a deterministic park rule; rerun an independent held-out set before adopting it.
