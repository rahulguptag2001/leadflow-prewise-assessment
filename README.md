# LeadFlow — Prewise AI engineer assessment prototype

A synthetic, end-to-end lead automation workflow for a technology-services
business. Python and Pydantic validate source events and evidence-backed
OpenAI structured outputs. SQLite provides CRM persistence, idempotency,
identity keys, status history, simulated outbox and review queue. A small
deterministic orchestrator controls all consequential actions.

## Setup (Windows PowerShell)

Python 3.11+ recommended. Extract the project and open it in VS Code.
Activate the environment, install dependencies, and test:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

For live model calls enter your own key locally, without printing or
committing it. Use a model that supports structured output and is available
in your OpenAI account. See [OpenAI documentation](https://platform.openai.com/)
for the available model names and pricing.

```powershell
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new("", (Read-Host "OpenAI API key" -AsSecureString)).Password
$env:OPENAI_MODEL = Read-Host "OpenAI model name"
python demo.py
```

On macOS/Linux activate with `source .venv/bin/activate` and set the key
securely (`read -s OPENAI_API_KEY; export OPENAI_API_KEY`). Set
`OPENAI_MODEL` to your chosen compatible model.

## Local webhook API

```powershell
uvicorn leadflow.api:create_app --factory --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs. Example synthetic POST /webhooks/website:

```json
{"submission_id":"demo-web-1","contact":{"email":"buyer@example.test"},"enquiry":"I am the founder. Need website. Approved $5000. Start next week."}
```

Example Instagram POST /webhooks/instagram:

```json
{"id":"demo-ig-1","sender":{"id":"synthetic-user","email":"buyer@example.test"},"text":"Need a website, budget undecided."}
```

Inspect /outbox, /review, /meetings and /leads/{lead_id}. Do not expose the
development server publicly. All messages and meetings are simulated.
Delete the local demo database before a fresh run if you need clean state.

## Evaluate the actual model

30 labeled synthetic cases cover clearly hot/warm/cold, ambiguity,
duplicates, adversarial/sensitive and noisy texts. Run both prompt variants
on the same model and dataset. Supply accurate USD rates per million tokens
for your chosen model from [OpenAI pricing](https://platform.openai.com/pricing/);
the harness will calculate estimated cost using returned usage. This makes
up to 60 live model calls plus retries, so check budget before running.

```powershell
$inputRate = Read-Host "USD per million input tokens"
$outputRate = Read-Host "USD per million output tokens"
python -m evaluation.run --input-usd-per-million $inputRate --output-usd-per-million $outputRate
```

The run writes reports/results.json and reports/report.md. These are live
evaluation artifacts only after you run the model. Review the misclassified
cases, update the failure analysis/reflection with actual results, and
defend the chosen prompt. Unit tests use clearly labeled fake model
responses to exercise behavior without an API key. No live model evaluation
is claimed from offline fixture tests. The completed live run is separately
recorded in [reports/report.md](reports/report.md), [results.json](reports/results.json),
and [demo-output.txt](reports/demo-output.txt).

## Deliverables

- Source, setup and architecture: this README and [architecture diagram](docs/ARCHITECTURE.md).
- Versioned prompts and schema: [prompt pack](docs/PROMPT_PACK.md).
- Signals and weights: [scoring rubric](docs/SCORING_RUBRIC.md).
- Evaluation: labeled JSON, [live report](reports/report.md), [results](reports/results.json), and repeatable runner under evaluation/.
- Product requirements: [mini PRD](docs/PRD.md).
- Demo video: [captioned live execution walkthrough](LeadFlow_Demo.mp4), derived from the actual recorded outputs; [recording outline](docs/DEMO_SCRIPT.md).
- [Reflection](docs/REFLECTION.md), complete with your observed results.

## Assumptions and limitations

Synthetic data only. Exact contact matching uses normalized email, international
phone and channel identifiers. Missing identities are not guessed. The
SQLite transaction protects status and local simulated outbox. Webhook retries
return stored results; identical cross-channel messages suppress repeated
follow-ups within a day. Per-lead automated messages capped at 3. Sensitive,
injection and opted-out cases never send outbound follow-ups. One low-confidence
clarification is sent only if contactable, with a review task. If no reply,
the stored score stays conservative. Real scheduled follow-up expiry and
production delivery/availability are outside this simulator.

## AI assistance disclosure

ChatGPT assisted with reviewing the assignment, drafting the architecture,
code, tests, synthetic evaluation cases, and documentation. Rahul must run
and review the code himself, check actual OpenAI outputs and generated demo, make any changes
needed, disclose further assistance, and be ready to explain all design
decisions. ChatGPT also assisted in running the live evaluation via GitHub Actions,
analyzing measured failures, and rendering the captioned demo from actual
execution traces. Before submitting, Rahul must review the work and be
ready to defend the choices; fixture tests are separate from the live results.
