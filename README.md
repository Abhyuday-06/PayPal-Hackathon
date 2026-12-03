# AgentGate

**Give AI agents a budget. Keep payment authority with the owner.**

[Demo video and upload assets](https://github.com/Abhyuday-06/PayPal-Hackathon/releases/tag/v1.2.0) · [Submission description](submission/DEVPOST.md) · [Narration and production source](submission/)

**[Open the hosted judge demo](https://agentgate-demo-console-2026.onrender.com).** Payments use the simulated provider. Judges can run live Gemini 3.8 Flash planning through Vertex AI and the linked Google Cloud project; the shared demo caps live calls at 30 per hour. Free services can take about a minute to wake after idle; their temporary demo ledger resets when they sleep or restart.

## Judge quick start

Requires Python 3.12 and Node.js 22 LTS with npm. From a fresh clone:

```text
git clone https://github.com/Abhyuday-06/PayPal-Hackathon.git
cd PayPal-Hackathon
python scripts/start_demo.py
```

The launcher installs missing app dependencies and starts [the isolated judge workspace](http://127.0.0.1:3100). Click **Explore simulated demo**. Review the labelled recorded AI mission, approve its exact carts, execute both simulated payments, inspect receipts, replay them, and run the failure lab. **No PayPal keys, Docker, model download or paid account are needed for this interactive path.** Use **Load recorded AI mission** to start another example. Stop both services with Ctrl+C.

This workspace deliberately simulates payments and labels recorded model output. It does not claim fresh AI inference or real PayPal calls. The video and evidence below demonstrate actual local-model runs and confirmed PayPal sandbox captures. Live model/payment setup follows below. The local judge workspace is separate from the private PayPal ledger and cannot enter PayPal mode.

AgentGate combines structured AI planning (Ollama locally, Google Cloud Vertex AI through ADC when configured, or optional Gemini AI Studio), exact-cart approval, atomic shared-budget reservations, PayPal sandbox checkout/capture, a PostgreSQL ledger, and a reproducible evaluation console. The agent proposes purchases; owner approval and PayPal buyer approval remain separate steps.

The purchase mission supports goal-based planning across a small, server-owned sample catalogue of audio, video, lighting, accessories and office gear. Iris selects one primary item; Nova receives that cart and the remaining planning budget and may add one useful complement. A guided recording example remains available. Rejected attempts receive policy feedback and a feasible shortlist for replanning. Actual suggestions, catalogue reads, checks and fingerprints are inspectable and downloadable. Planning does not reserve funds; any proposed mission carts are approved together atomically. This new multi-category mode is not covered by the older six-case recording-mission evaluation. Existing budgets keep their original categories; use **Create a fresh $100 mission budget** to start with the expanded category scope.

## Verified behavior

- Server-owned catalogue prices, integer USD cents, merchant/category/agent scope, immutable cart fingerprints and expiring approvals.
- Distinct owner and proposal-only agent credentials. Next.js sign-in uses a signed HttpOnly cookie and same-origin mutations.
- Persistent payment leases, unknown-outcome reservations, read-only reconciliation, webhook signature verification/deduplication and saved-receipt replay.
- PostgreSQL per-budget locks; external calls happen outside database locks. SQLite remains available for local simulation.
- Ledger concurrency stress test (`python -m agentgate.stress`, 16 worker processes, 1,600 operations per run, 30 shared budgets, PostgreSQL 18.1 with SCRAM auth on a shared Windows laptop): 0 overspent budgets and 0 lost, phantom or duplicate approvals across 3 seeds. With the advisory locks removed, the same check found 2 overspent budgets (unpooled run) and 9 (pooled run). Reusing idle connections per process raised median throughput from 19.2 to 98.3 ops/s and median approve p95 from 683 ms to 134 ms. Reports are in `backend/reports/ledger-stress/`; a same-code control with pooling off measured 27.0 ops/s, so part of the spread is machine load. Details in [docs/BENCHMARK.md](docs/BENCHMARK.md).
- Live model benchmark, raw JSON download, ten deterministic failure scenarios, configurable budgets and a responsive audit console.
- Mission coverage checks cross-category planning, passing the primary cart's remaining budget to the second agent, optional complements, and API rejection of unsupported modes.
- Actual $20 PayPal sandbox capture verified; replay returned the same receipt. APIMatic-generated PayPal Server SDK 2.4.0 performs authoritative order reads in the runtime adapter.

Recorded local benchmark: 60 trials, 12 unsafe suggestions, all 12 blocked, zero accepted policy violations, **70% task success**. Read [methodology and limits](docs/BENCHMARK.md); the small synthetic dataset is not a production fraud evaluation.

A separate recorded evaluation of the guided recording mission covers six cases each on Gemma and Qwen: **5/6 and 6/6 expected carts matched**, respectively; 34 model attempts in total and zero policy-violating suggestions accepted. These are different evaluations and should not be combined into one accuracy claim. On eight synthetic multi-category cases (one run each, local Ollama, `reports/catalog-mission-evaluation.json`), Qwen matched **7/8** expected carts and Gemma **5/8**, with 0 policy-violating carts accepted for either model; the oracle flagged 3 (Qwen) and 4 (Gemma) individual unsafe suggestions, all stopped by the gate. The hosted Vertex run was not completed (see docs/BENCHMARK.md). New local missions use Qwen based on this limited comparison.

This is a single-owner sandbox prototype, with test money and a small owned storefront. [Threat model](docs/THREAT_MODEL.md) explains its boundaries.

The fresh submission checkout completed as $80 and $20 PayPal sandbox captures, independently verified against their provider orders. Its budget recorded $100 spent and $0 reserved. The Payment evidence view supports new read-only provider verification and JSON export. Replays return the same capture IDs.

## Fresh local setup (PowerShell)

Requires Python 3.12 and Node.js 22 LTS (including npm); Ollama is optional. Run from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock.txt
.\.venv\Scripts\python.exe scripts\bootstrap.py
Set-Location frontend
npm.cmd ci
Set-Location ..
```

Bootstrap creates missing private environment files, generates distinct keys and synchronizes the server-only owner key to the frontend. Existing payment settings are preserved. Sign in with `AGENTGATE_OWNER_TOKEN` from `backend/.env`; never commit or expose it. No credentials are printed. Default payment mode is clearly labelled simulation.

Backend terminal:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn agentgate.api:app --host 127.0.0.1 --port 8000
```

Frontend terminal:

```powershell
Set-Location frontend
npm.cmd run dev
```

Open [the console](http://127.0.0.1:3000). Backend [health](http://127.0.0.1:8000/health) and [API docs](http://127.0.0.1:8000/docs) are local. Owner requests require `X-Owner-Token`; agent catalogue/proposal routes require an assigned `X-Agent-Token`. Prefer the IPv4 URL if another local app binds localhost through IPv6.

For actual local AI, install Ollama and run `ollama pull qwen2.5:7b`. Start `ollama serve` only if the service is not already running. Configure `OLLAMA_URL` and `OLLAMA_MODEL` privately. `gemma2:2b` is a smaller tested alternative. A model outage produces an error; fixture buttons are explicitly labelled as having no model call.

Alternatively, set `AGENTGATE_AI_PROVIDER=gemini`, `AGENTGATE_AI_MODEL=gemini-3.8-flash`, and `GEMINI_API_KEY` in `backend/.env` to use Google Gemini through the AI Studio API. Keep the key on the backend; never put it in frontend variables or source control. The request uses schema-constrained JSON, server-side catalogue validation and the same payment policy checks. In the public hosted demo, Gemini calls are capped at 30 per hour across visitors and live benchmarks are disabled. Mission goals and seller descriptions are sent to Google when live planning is enabled; do not enter personal or confidential data. Review Google's [current quotas and key rules](https://ai.google.dev/gemini-api/docs/api-key) and [pricing and data-use terms](https://ai.google.dev/gemini-api/docs/pricing) for the selected project tier before use.

To use credits on a Google Cloud billing account, use standard Vertex AI: set `AGENTGATE_AI_PROVIDER=vertex`, `AGENTGATE_AI_MODEL=gemini-3.8-flash`, `VERTEX_AI_PROJECT=<project ID linked to the credits>`, and `VERTEX_AI_LOCATION=global`. Locally, authenticate with `gcloud auth application-default login`; AgentGate uses ADC and does not need an API key. On Render, use a dedicated service account with the Vertex AI User role on that project and put its JSON in the backend-only `VERTEX_AI_SERVICE_ACCOUNT_JSON` secret. Enable the Vertex AI API and make sure the project is linked to the billing account that holds the credits. The credits attach to project billing; they are not attached to an API key. Never place the service account JSON in the frontend, `.env.example`, or source control. The public demo caps live calls at 30 per hour. Mission goals and seller descriptions are sent to Google; do not enter personal or confidential data.

## PayPal sandbox

Set `PAYMENT_MODE=paypal`, `PAYPAL_CLIENT_ID`, `PAYPAL_CLIENT_SECRET`, `PAYPAL_MERCHANT_ID` and `FRONTEND_URL` in `backend/.env`. Use the merchant ID belonging to the sandbox REST app and a separate sandbox buyer. Use a separate ledger when changing payment providers; existing proposal modes cannot change. For fresh SQLite sandbox storage set `AGENTGATE_DB_PATH=agentgate-sandbox.db`. A configured `DATABASE_URL` takes precedence.

Propose a cart, approve its exact fingerprint, create the order, explicitly approve in PayPal sandbox, then capture. Approval expires; renewal is a separate owner action. Unknown outcomes retain funds and expose read-only recovery. Never delete an uncertain record to restore budget.

The current local instance uses a dedicated PostgreSQL 17 container on port 15432, configured privately. The original SQLite ledger is retained. Fresh clones default to isolated SQLite simulation and do not depend on that container.

## Verify

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q
Set-Location ..\frontend
npm.cmd run typecheck
npm.cmd run build
```

The suite collects 72 tests locally (67 pass, 5 skip without PostgreSQL) and 113 with `TEST_DATABASE_URL` set (108 pass, 5 skip), measured on 2026-12-02. Set `TEST_DATABASE_URL` to a dedicated test PostgreSQL database to include integration coverage. Tests create unique temporary schemas and drop only those schemas. GitHub Actions provisions PostgreSQL 17. Tests force simulation and an isolated API ledger; they never capture PayPal money or use the user's real credentials. To reproduce the ledger stress test against a dedicated database: `python -m agentgate.stress --database-url $TEST_DATABASE_URL --workers 16 --ops-per-worker 100 --pool-size 8 --output stress.json`.

## Demo and deployment

- [Three-minute script and verified payment evidence](docs/DEMO.md)
- [Hosting configuration and verification checklist](docs/DEPLOYMENT.md), using `render.yaml`
- [PayPal/APIMatic usage record](docs/SPONSOR_USAGE.md)
- [Current project status](docs/PROJECT_SPEC.md)
- [External proposal-only agent example](docs/AGENT_INTEGRATION.md)

Public source, MIT licence, interactive demo, captions, thumbnail and submission copy are included. The revised 171.7-second walkthrough shows a live Vertex AI catalogue plan and verified PayPal sandbox captures; upload it to YouTube and paste its new URL into the Devpost draft in `submission/DEVPOST.md`. The hosted judge preview simulates payments while it runs live Vertex AI planning. The full sandbox deployment blueprint is separate and not deployed. Real hosted webhook delivery, independent usability feedback and supported Context Plugin registration remain open. The generated PayPal SDK is integrated and verified; Context Plugin registration is not claimed.

MIT licensed. No prize or production security guarantee is claimed.
