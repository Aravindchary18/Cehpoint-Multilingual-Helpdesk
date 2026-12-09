# Cehpoint Multilingual Helpdesk

**Hindi, Bangla and English helpdesk with automatic routing**  
Release: **1.0.0** · Python **3.11+** · FastAPI · SQLite

## Overview

A small, self-contained support desk for customers writing in English, Hindi, Bangla, romanised Hinglish or romanised Banglish. The public form and email-style JSON import create persisted tickets, detect language and script, classify category and urgency, and send the request to a configured queue. Agents can work the thread, add internal notes, change status, track an SLA, correct the initial route, and draft a language-matched response through an OpenAI-compatible LLM endpoint.

The included corpus contains 600 labeled synthetic tickets. A first run loads them into SQLite as clearly marked sample records. A new database is created without replacing existing data.

## What it does

- Public web form and JSON email-style import; each accepted request returns a `CHP-<year>-<number>` ticket number.
- English, Devanagari Hindi, Bengali-script Bangla, romanised Hinglish and Banglish language/script handling.
- Character n-gram TF-IDF/logistic-regression classifiers trained from the included labeled corpus for language, category and urgency, with explicit security and urgency term safeguards.
- Five categories: billing, technical, security incident, account and other. Urgency labels are urgent and normal.
- Editable category-to-queue rules, a configurable confidence threshold, and a Triage queue for low-confidence language or category results.
- Agent and admin logins, role checks, queues, ticket conversation, private notes, status changes, reroute corrections, audit history and live SLA countdowns.
- Reply drafts from a configurable OpenAI-compatible chat-completions endpoint. Drafts are checked for customer language/script and blocked if they request confidential payment/authentication details or assert an unverified completed action. If repeated unsafe outputs occur, the agent receives an explicitly labelled, language-matched safe template to review/edit. Replies are only added to the thread after an agent submits them; this app does not send real email.
- Reports for ticket volume by language and category, agent-reviewed routing accuracy, reroutes and actual first-response times.
- Health endpoint, application logs, validation and a per-address public submission rate limit.

## Problem statement and scope

The assessment describes support requests across India and West Bengal that currently need manual reading and forwarding. The helpdesk focuses on intake, classification, correct routing, agent review and a reply draft in the customer’s language.

Out of scope per the assessment: real mail-server integration, voice tickets and languages beyond English, Hindi and Bangla. The default urgent/normal SLA targets (1 hour and 24 hours) are sample settings in `config/settings.toml`, not Cehpoint service-level promises.

## Architecture

```text
Browser public form ─┐
                     ├── FastAPI ── classifier and routing rules ── SQLite
Email-style JSON ────┘                   │
                                        ├── Agent/admin HTML workspace
                                        └── OpenAI-compatible model endpoint (reply drafts)
```

- `app/main.py`: HTTP routes, authentication dependencies, workspace, reporting and health checks.
- `app/classifier.py`: script detection, trained language/category/urgency pipelines and holdout evaluation.
- `app/operations.py`: validation, routing, SLA calculation, ticket creation and sample seeding.
- `app/database.py`: SQLite schema, transactional writes, seed users, queues and routing rules.
- `app/reply.py`: configurable chat-completions client, local Qwen3 Instruct-2507 reply generation, language/script validation, and safety-checked editable fallback.
- `app/templates/`, `app/static/`: server-rendered responsive UI.
- `data/synthetic_tickets.jsonl`: 600 labeled, deterministic synthetic records.

## Routing methodology

The included training corpus has 200 English Latin tickets, 100 Hindi Devanagari tickets, 100 romanised Hindi tickets, 100 Bengali-script Bangla tickets and 100 romanised Bangla tickets. Native scripts provide a direct language signal; Latin-script text is classified by character n-grams. Category and urgency are learned from the labeled corpus. Security indicators such as a hacked account or ransomware force the security-incident category and urgent priority. Explicit urgency words also raise priority; otherwise the request starts at normal urgency.

An admin can edit each category’s queue and the confidence threshold. Routing uses the lower of language and category confidence, since those drive queue selection. Below the threshold, the ticket goes to Triage. The default category queues are Billing, Technical, Security, Account and General. The evaluator’s required hacked-account/ransomware cases route to Security under the default rules.

Classifier results are measured on a stratified 20% holdout from the 600 synthetic records. This is a controlled synthetic benchmark, not an estimate for real customer traffic. See [`artifacts/accuracy_report.md`](artifacts/accuracy_report.md). Run `python scripts/evaluate_classifier.py` to regenerate it.

## Prerequisites

- Windows PowerShell 5.1+ or PowerShell 7.
- Python 3.11 or later on `PATH`.
- Internet access during first installation to fetch the pinned Python packages.
- Optional, for reply drafting: a local Ollama service or another OpenAI-compatible chat-completions endpoint. The default points to Ollama at `http://127.0.0.1:11434/v1` with Qwen3 `qwen3:4b-instruct`; the application uses Ollama's native `/api/chat` endpoint with the non-thinking Qwen3 Instruct-2507 model and a bounded reply budget. No external API credential is required. The helpdesk itself starts without the model, but the draft action reports a clear error until an endpoint is available.

## Install

Open PowerShell in the project directory, then run:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

The script creates `.venv`, installs `requirements.txt`, and writes a fresh random `APP_SECRET_KEY` plus unique initial admin/agent passwords to `.env` if no `.env` exists. It does not overwrite an existing `.env`. On a clean computer, this is the complete dependency/configuration setup; no database command is needed. The first server start creates the SQLite schema and imports the 600 sample tickets.

If your terminal is already an unrestricted PowerShell session, `& .\scripts\install.ps1` is equivalent.

## Configure

The installer writes `.env` from `.env.example`. The main variables are:

| Variable | Purpose |
|---|---|
| `APP_SECRET_KEY` | Random signing key for the eight-hour agent session cookie; generated by the installer |
| `DATABASE_PATH` | SQLite file path; default `data/helpdesk.sqlite3` |
| `PUBLIC_RATE_LIMIT` | Public ticket submissions allowed per client address per minute; default `10` |
| `LLM_BASE_URL` | Base URL or full chat-completions URL for an OpenAI-compatible provider |
| `LLM_MODEL` | Model identifier sent to that provider |
| `LLM_API_KEY` | Optional bearer token; keep it in `.env`, never commit it |
| `LLM_TIMEOUT_SECONDS` | Model request timeout; default `360` seconds to allow local model loading and generation |
| `DEMO_ADMIN_USERNAME`, `DEMO_ADMIN_PASSWORD` | Initial local admin account, created only if missing |
| `DEMO_AGENT_USERNAME`, `DEMO_AGENT_PASSWORD` | Initial local agent account, created only if missing |

The installer generates unique passwords for the initial `admin` and `agent` accounts and stores them only in the ignored local `.env` file. Read those values from `.env` when signing in. Existing accounts are never silently reset when the application starts. Set your own unique passwords before deployment.

### Local model (Ollama)

Install and start Ollama separately. The recommended model is `qwen3:4b-instruct`. Check whether it is already installed before downloading:

```powershell
ollama list
ollama pull qwen3:4b-instruct
```

Run `ollama pull qwen3:4b-instruct` only when it is missing. The installer reuses an installed `qwen3:4b-instruct` model and migrates the previous `qwen3:4b` Thinking-model setting when that local model is present. The 4B Q4_K_M model is approximately 2.5 GB and supports more than 100 languages, including Hindi and Bangla. On Windows the Ollama app normally starts its local service automatically. If it is not running, start `ollama serve` in a separate terminal; do not start a second server when Ollama is already listening on port 11434.

```dotenv
LLM_BASE_URL=http://127.0.0.1:11434/v1
LLM_MODEL=qwen3:4b-instruct
LLM_API_KEY=
LLM_TIMEOUT_SECONDS=360
```

Ollama exposes an OpenAI-compatible `/v1/chat/completions` endpoint; see the [official compatibility reference](https://github.com/ollama/ollama/blob/main/docs/api/openai-compatibility.mdx). The helpdesk checks that returned text uses the customer’s language/script, but an agent must review every draft for accuracy and tone.

### Hosted API

Set the provider’s OpenAI-compatible base URL, model identifier and key in `.env`:

```dotenv
LLM_BASE_URL=https://your-provider.example/v1
LLM_MODEL=your-model
LLM_API_KEY=your-secret-key
```

Do not place a live key in `config/settings.toml`, the README, source code or release archive. Restart the server after changing `.env` or `config/settings.toml`.

## Start the application

From the project root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open the public form at <http://127.0.0.1:8000>. Agent sign-in is at <http://127.0.0.1:8000/login>. The OpenAPI reference is at <http://127.0.0.1:8000/docs>, health is at <http://127.0.0.1:8000/health>, and the internal workspace is at <http://127.0.0.1:8000/agent>.

The database and sample records initialize automatically on first startup. Stop the server with `Ctrl+C`.

## Use the helpdesk

1. Submit the public form in English, Hindi, Bangla, romanised Hinglish or Banglish. Do not include passwords, OTPs or card details.
2. Keep the displayed ticket number and queue result.
3. Sign into `/login` as the demo agent or admin.
4. Open a ticket from the workspace. Review the language, category, confidence and urgency; add a private note or update its status.
5. For a reply draft, configure and start the model endpoint first. Generate a draft, edit it, then add it to the ticket thread. No email is sent.
6. If the route or category is wrong, use “Correct or reroute.” The action is saved in ticket history and used in the routing-accuracy report.
7. Admins can edit queue rules, the confidence threshold and agent accounts at `/admin/rules`. Reports are at `/reports`.

### API example: email-style JSON import

```powershell
$body = @{
  from = 'Riya Das <riya@example.test>'
  subject = 'পেমেন্ট নিয়ে সাহায্য চাই'
  text = 'আমার অ্যাকাউন্ট থেকে টাকা কেটে গেছে কিন্তু রসিদ পাইনি'
} | ConvertTo-Json

Invoke-RestMethod -Method Post `
  -Uri 'http://127.0.0.1:8000/api/tickets/import' `
  -ContentType 'application/json; charset=utf-8' `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
```

The response includes `ticket_number`, language/script, category, urgency, confidence values and assigned queue. Supported JSON aliases are `from` or `customer_email`/`email`, `body` or `text`/`message`, and `customer_name` or `name`.

### Example routing

| Input | Expected result with default rules |
|---|---|
| `My card payment failed and I need a refund` | English · billing · Billing queue |
| `मेरा अकाउंट हैक हो गया है` | Hindi · security incident · urgent · Security queue |
| `র‍্যানসমওয়্যার আমার কাজের ফাইল লক করেছে` | Bangla · security incident · urgent · Security queue |
| `Amar account theke taka kete geche kintu receipt paini` | Romanised Bangla · billing · Billing queue |

An ambiguous message with low language/category confidence is assigned to Triage for agent review.

## Tests and evaluation

Run the full test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Check dependencies and compile the application:

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall -q app scripts tests
```

Regenerate the per-language held-out accuracy table:

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_classifier.py
```

The tests cover native and romanised language/script detection, Unicode preservation, the 600-row dataset and held-out measurement, routing/security behavior, form and JSON intake, input validation and rate limiting, persistence, agent/admin permissions, notes/replies/statuses, audited rerouting/report feedback, SLA targets, placeholder-password rejection, model-provider request/error handling and the health/API pages. The live LLM request is not mocked as a success in the app; automated tests use an explicit mocked provider response.

## Security and data

- Passwords use salted `scrypt` hashes; session cookies are signed, HTTP-only and expire after eight hours.
- Admin endpoints enforce roles. Request text is length-validated and escaped by the HTML templates.
- The public form/import use a per-process, per-IP sliding rate limit. Run one Uvicorn worker for this in-memory limit; use an edge proxy for multi-worker deployment.
- SQLite changes are committed in transactions. The first run seeds only when sample tickets are absent; the app never replaces existing ticket data.
- Synthetic samples use `.test` email addresses and are clearly marked. They contain no real customer records.
- `.env`, SQLite files, virtual environments, logs, and caches are excluded from version control/release ZIPs.

## Limitations

- The 600 examples are synthetic and templated. The reported 100% held-out scores apply only to that constructed corpus; performance on unseen, mixed-language real customer requests needs language-speaker validation and a broader test set.
- Romanised Hinglish/Banglish detection is based on character n-gram evidence and may be uncertain for very short or heavily English-dominant text; low-confidence language/category results go to Triage.
- Reply drafting requires a reachable configured LLM API or local model. A repeated safety-check rejection produces an explicitly labelled safe template rather than exposing unsafe model text. See `REPLY_DRAFT_VALIDATION_REPORT.md` for live provider and language results; no native-speaker approval is claimed until a Hindi/Bangla speaker reviews the drafts.
- The assessment asks for twenty reply drafts to be checked by a Hindi or Bangla speaker. That human review is still required before claiming the language/tone check complete.
- No real email is sent; replies are stored in the ticket thread. The public submission returns its number on the page and does not send confirmation mail.
- The app is a compact single-process assessment application. Its in-memory rate limiter is not shared between processes.

## Troubleshooting

| Issue | Fix |
|---|---|
| `python` is not found or is older than 3.11 | Install Python 3.11+ and reopen PowerShell so `python` is on `PATH`. |
| PowerShell blocks the install script | Run `powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1` from this directory. |
| pip cannot reach the package index | Check the network/proxy and retry the installer; it stops with a nonzero error and does not claim success. |
| `APP_SECRET_KEY is missing` | Re-run the installer or set a random 32+ character value in `.env`, then restart. |
| Port 8000 is already in use | Change `--port 8000` to another local port and open the matching URL. |
| Reply draft says model unavailable | Confirm Ollama is running, run `ollama list`, and verify `qwen3:4b-instruct` is listed. If missing, run `ollama pull qwen3:4b-instruct`. Check that `LLM_BASE_URL` is `http://127.0.0.1:11434/v1`; restart the helpdesk after changing `.env`. |
| Reply draft fails language or safety checks | The model is retried; repeated unsafe content is blocked and replaced with a clearly labelled safe template. Review and edit any draft/template before adding it to the thread. |
| Ticket is in Triage | Review its language/category confidence and correct the category or destination in the ticket workspace; admins can adjust the threshold. |

## Uninstall

Stop the server with `Ctrl+C`. Keep a copy of `data/helpdesk.sqlite3` first if you need the tickets. To remove the local install, delete `.venv` and `.env`. To erase the local ticket database as well, separately delete `data/helpdesk.sqlite3` after backing it up. Removing the database is destructive and cannot be undone.

## Release and demo

The source release is versioned in `VERSION` and documented in `CHANGELOG.md`. Create a clean ZIP (source, tests, data, configuration and reports; no `.env`, local database or virtual environment) with:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_release.ps1 -OutputDirectory .\submission
```

The script extracts and checks the archive before reporting its path.

The full authenticated Cehpoint portal brief specifies these separate hand-in items:
- A versioned source ZIP containing the installable application, README and CHANGELOG.
- The per-language accuracy report.
- A **5–8 minute demo video** showing installation and real use.
- Upload both the ZIP and demo video to Google Drive and provide a share link.

The portal brief also asks for a Hindi or Bangla speaker to review twenty generated reply drafts and correct tone or wording. Do not mark that human review complete based only on automated tests. The assessment is a five-working-day process: choose or confirm the start date in the portal and submit a short typed progress report at the end of each working day. The assignment email is a summary; the authenticated portal brief contains the detailed deliverables.

