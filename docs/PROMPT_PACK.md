# Prompt pack

Source of truth: `leadflow/prompts.py` (baseline and evidence-enhanced prompts).
The strict evidence schema is in `leadflow/models.py`, exported by
`strict_schema()` in `leadflow/llm.py`. Both prompts use identical schema,
model, dataset and policy to isolate the effect of prompt wording. Preserve
versions in history and the evaluation report.

- Baseline: explicit service scope, evidence-only extraction, controlled
  attributes, conservative definitions of budget/time/authority.
- Evidence-enhanced: strengthens untrusted-input boundary, explicit quote
  verification, uncertainty, mixed-language handling and sensitive case
  treatment.
- Repair: a fixed instruction asks for valid JSON after malformed output.
  Retries are bounded; no user or earlier malformed model text is added to
  instructions. The model has no tools and cannot send or schedule.
