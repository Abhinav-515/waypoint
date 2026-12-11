# Waypoint

A stateful assistant that answers document and analytics questions safely,
with human approval for risky actions.

## Setup
    python -m pip install -e .
    Add GEMINI_API_KEY to a .env file

## Run (interactive approval demo)
    python -m waypoint.cli
    python -m waypoint.cli "I want a refund" A1001

## MCP server
    python -m waypoint.mcp_server

## Test
    python -m pytest -v

## Demo
See `DEMO.md` for the Sprint 2 demo script (restart persistence, document and SQL questions, blocked unsafe SQL).

## Stateful workflow, approval and MCP (Days 16-18)
A refund request flows through a LangGraph state machine:
classify intent, fetch the order, draft a refund, wait for human approval,
then issue the refund or reject it safely.

- Day 16: conditional routing and retries in `graph.py`, with Gemini calls in `llm.py`.
- Day 17: `human_approval` pauses the graph with an interrupt. A reviewer approves or rejects, and the graph resumes.
- Day 18: `mcp_server.py` and `mcp_client.py` expose order data as an MCP tool, so the graph fetches trusted data through MCP.
- Sprint 1: a golden evaluation set checks intent classification.
- `tests/test_graph.py` and `tests/test_mcp.py` cover these days.

## Persistence (Day 19)
Workflow state is stored in PostgreSQL instead of memory.

    Add DATABASE_URL to .env (postgresql+psycopg://user:password@localhost:5432/waypoint)

- `db.py` opens a LangGraph PostgreSQL checkpointer and creates its tables.
  A paused approval survives a process restart and can be resumed later.
- `runs.py` keeps a readable `workflow_runs` table: one row per request,
  with status (awaiting_approval, completed, rejected) and result.
- `tests/test_persistence.py` covers both, without calling the LLM.

## Relational data and vector memory (Day 20)
Run `python -m waypoint.seed` once to create and fill the `customers` and `orders` tables.

- `seed.py` creates `customers` and `orders` (with a foreign key) and adds extra rows for analytics.
  It reuses `data.py` and is safe to re-run.
- `embeddings.py` creates 768-dimension Gemini embeddings.
- `vectors.py` creates the pgvector tables `doc_chunks` (document search) and
  `entity_memory` (facts about customers and orders), with HNSW cosine indexes.
- `memory.py` provides `add_document`, `search_docs`, `remember` and `recall`.
- `tests/test_memory.py` checks chunking and ranking with fake embeddings, so it makes no API calls.

## Safe Text-to-SQL and routing (Day 21)
The agent answers both document questions and database analytics, with four safety layers on the SQL path.

    READONLY_DATABASE_URL is written to .env by the read-only role step (never commit it)

- `sql_agent.py` injects the live schema into the prompt, then checks every query:
  a validator (one SELECT only, no comments or write keywords, allowed tables only),
  an `EXPLAIN` dry-run, and execution through a read-only role capped at 100 rows.
  If a query fails, the exact error is sent back to Gemini for up to 3 attempts.
- The PostgreSQL role `waypoint_ro` can only SELECT from `customers` and `orders`,
  runs read-only sessions and has a 5 second statement timeout.
- `agent.py` routes each question to document search (pgvector) or SQL analytics.
- Gemini calls retry on 503 and fall back to the fast model on 503 or 429 quota errors.
- `tests/test_sql_agent.py` and `tests/test_agent.py` run offline, with no API calls.
- `gemini_fallback.py` remembers for one hour (per process) that the smart model hit its daily quota,
  so later calls skip straight to the fast model instead of waiting through retries.

## Multimodal PDF parsing (Day 22)
`pdf_parser.py` turns a PDF into searchable knowledge.

- Text and tables are extracted with `pdfplumber`. Tables become lines such as `North | 120,000`.
- Charts are images, so each one is cropped and read by Gemini vision (fast model).
  If vision fails, the parser notes that the chart could not be read and carries on.
- `ingest_pdf(path, source)` stores the pieces in `doc_chunks`, so the existing router in `agent.py`
  answers questions about the PDF with no other changes.
- `samples/q3_sales_report.pdf` is a generated example with a table and a chart.
- The router prompt now lists what the database holds, so report questions go to document search, not SQL.
- `tests/test_pdf_parser.py` runs offline with a fake vision function.

## LoRA fine-tuning (Day 23)
A small model is fine-tuned to classify messages as `refund` or `support`, on CPU only.

    pip install -e ".[ml]"      (for CPU-only PyTorch use: pip install torch --index-url https://download.pytorch.org/whl/cpu)
    python scripts/train_intent_lora.py data/intent_train_v2.jsonl models/intent_lora_v2

- `data/` holds generated training sets (v1: 400 rows, v2: 600 rows with refund-word hard negatives)
  and `intent_test.jsonl`, 40 held-out hard cases that never appear in training or the golden set.
- `scripts/train_intent_lora.py` trains a LoRA adapter on DistilBERT (about 1% of parameters, about 2.5 minutes on a 2-core CPU).
- `models/` holds the two small adapters (about 3 MB each). The base model downloads from Hugging Face.
- Results on the 40 hard cases: v1 77.5% (31/40), v2 90.0% (36/40). v2 was built after seeing v1's mistakes,
  so it is not a fully blind result.
- `tests/test_intent_data.py` checks labels, leakage and adapter files, with no model calls.

## Benchmark: prompt optimization vs LoRA (Day 24)
Full report: `results/BENCHMARK.md` (regenerate with `python scripts/make_report.py`).

| Option | Accuracy (20-case subset) | Mean latency | Est. cost per 1,000 requests |
|---|---|---|---|
| Base prompt (gemini-3.5-flash-lite) | 95% | 1759 ms | $0.043 |
| Optimized prompt (same model) | 100% | 2962 ms | $0.075 |
| LoRA v1 (DistilBERT, CPU) | 75% | 64 ms | $0 in API fees |
| LoRA v2 (DistilBERT, CPU) | 95% | 53 ms | $0 in API fees |

- The Gemini runs use a fixed seeded 20-case subset (`data/intent_bench20.jsonl`) to fit the free-tier quota.
  `scripts/bench_prompt.py` is resumable and retries 503 errors; `scripts/bench_lora.py` scores the adapters.
- With 20 cases one miss is 5 points, so the prompt results are indicative only. LoRA v2 was tuned after seeing v1's misses.
- Cost is an estimate from token counts at $0.30 / $2.50 per 1M input / output tokens (paid tier).
- `tests/test_benchmark_results.py` checks the saved results offline.

## Guardrails (Day 25)
`guardrails.py` screens text at the two places users can type: `cli.py` and `agent.ask`.

- PII redaction: emails, card numbers (Luhn-checked, so ordinary long numbers are not flagged) and phone numbers
  are masked before text reaches Gemini or the database. Model answers from documents are redacted too.
- Prompt-injection screening: phrases such as "ignore all previous instructions" are refused before any model call.
  The CLI records the request as `blocked` in `workflow_runs`; `ask` returns route `blocked`.
  This is a first line of defence, not a complete one. The graph still treats the request as data between markers.
- Token budget: prompts over an estimated 4000 tokens (about 4 characters per token) are rejected.
- `llm.py` and `graph.py` are unchanged, because a blocked request never reaches them.
- `tests/test_guardrails.py` and `tests/test_guard_wiring.py` run offline.

## Support and Refund Workflow API (Day 29)

The FastAPI service exposes the existing LangGraph workflow through HTTP.

Start the API (PostgreSQL must be running and `.env` must contain `DATABASE_URL`). Set `WAYPOINT_API_TOKEN` in the server environment before starting the API:

    $env:WAYPOINT_API_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
    Write-Host $env:WAYPOINT_API_TOKEN
    python -m uvicorn waypoint.api:app --host 127.0.0.1 --port 8000

- `GET /health` checks service availability.
- `POST /v1/workflows` starts a support or refund workflow.
- `GET /v1/workflows/{thread_id}` retrieves workflow status and details.
- `POST /v1/workflows/{thread_id}/approval` approves or rejects a pending refund.

Interactive API documentation is available at `http://127.0.0.1:8000/docs`.

Example PowerShell request:

    $body = @{ request = "I want a refund"; order_id = "A1001" } | ConvertTo-Json
    $headers = @{ Authorization = "Bearer <paste-the-generated-token>" }
    Invoke-RestMethod -Uri http://127.0.0.1:8000/v1/workflows -Method Post -Headers $headers -ContentType "application/json" -Body $body

Refund execution is simulated; no real payment is transferred. Workflow endpoints require a Bearer token configured through `WAYPOINT_API_TOKEN`; `/health` remains public. This is shared-token authentication, not per-user authorization. Keep the token secret and use test data only.

## CI/CD (Day 29)

GitHub Actions workflow: `.github/workflows/ci.yml`.

- Runs on pushes and pull requests targeting `master`.
- Starts PostgreSQL with pgvector.
- Runs Ruff linting, formatting checks and the complete pytest suite.
- Runs the 12-case Gemini classification evaluation when the `GEMINI_API_KEY` repository secret is configured; otherwise that evaluation is skipped.

The hosted GitHub Actions workflow has completed successfully.

## Project status
Days 16-30 of the extended roadmap have been implemented and locally verified. Hosted GitHub Actions is green; staging deployment remains pending. The current local suite has 122 passing tests.

| Sprint | Days | Topic | Status |
|---|---|---|---|
| 1 | 16-18 | Stateful workflows, human approval, MCP | Done |
| 2 | 19-21 | PostgreSQL persistence, pgvector memory, safe Text-to-SQL | Done |
| 3 | 22-24 | Multimodal PDF parser, prompt optimization vs LoRA benchmark | Done |
| 4 | 25-27 | Guardrails, semantic caching, tracing | Done |
| 5 | 28-30 | Design doc, CI/CD, staging deployment, final demo | Local API verification and load tests complete; hosted CI green; staging pending |

Known gaps:
- The API uses a shared Bearer token; it does not yet provide per-user authentication or role-based authorization.
- The SQL self-correction loop is proven only by an offline test, because every live query succeeded first time.
- Docker image build and staging deployment remain unverified.
- The Gemini free tier allows 20 requests per day per model, so live demos can hit quota errors.

## Staging deployment

- Service: https://waypoint-staging-ru1d.onrender.com (Render, Docker, free plan; sleeps when idle, first request can take 50+ s)
- Blueprint: render.yaml, auto-deploy off, deploy manually from the Render dashboard
- Database: Neon staging branch. Roles: waypoint_staging (app, read/write), waypoint_readonly (Text-to-SQL, SELECT only)
- Environment variables (set in the Render dashboard, never committed): DATABASE_URL, READONLY_DATABASE_URL, GEMINI_API_KEY, WAYPOINT_API_TOKEN
- Auth: Bearer token on /v1/* routes; requests without a token return 401

### Staging verification (2026-12-11)

- Smoke tests passed: health, auth (401), plain workflow, persistence read-back, refund approval pause and resume (A1001, simulated)
- Read-only role verified: SELECT allowed, DELETE refused
- Load test /health: 100 requests, 10 concurrent, 100% 200, p50 329 ms, p95 1387 ms
- Load test POST /v1/workflows: 6 requests, 3 concurrent, 100% 201, p50 5420 ms, max 7570 ms

### Known limitations

- The /v1/workflows support path (graph.py, answer_support) answers from the model only and does not search ingested documents. Document Q&A is implemented in agent.py (search_docs) but is not wired into the API workflow. Example: asked about the HTTP status for an invalid request body, the staging API answered 400, while the ingested design doc says 422.
- Staging doc_chunks holds 45 chunks from docs/TECHNICAL_DESIGN.md and docs/EDGE_CASE_TEST_PLAN.md for retrieval testing.
- Follow-up: route support questions through search_docs, then re-run the golden-dataset eval before merging.
