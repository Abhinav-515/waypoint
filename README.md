# Waypoint â€” AI-Powered Customer Support & Refund Workflow Platform

Waypoint is a stateful AI-powered customer support platform built with **LangGraph, FastAPI, React, PostgreSQL, and Gemini**.

It handles customer support and refund requests through structured workflows, retrieves trusted order information, applies safety guardrails, and pauses sensitive actions for human approval.

## Live Demo

**Production-style staging dashboard:**
https://waypoint-staging-ru1d.onrender.com

- Hosting: Render (Docker, free instance)
- Database: PostgreSQL (Neon)
- Deployment: Manual deployment from the `master` branch
- Availability: The free Render instance may sleep after inactivity, so the first request can take longer.

> **Demo limitation:** Refund execution is simulated. The application demonstrates workflow orchestration and approval, not an actual payment-provider refund.

## Key Features

### 1. Stateful AI Workflows
- LangGraph-based workflow orchestration.
- Intent classification and structured workflow routing.
- Trusted order lookup.
- Document-retrieval context for customer-support answers.
- Refund request drafting and validation.
- Persistent workflow state using PostgreSQL checkpointers.
- Workflow resume after human approval or rejection.

### 2. Human-in-the-Loop Approval
- Refund requests pause before sensitive execution.
- Review order details, amount, and proposed action.
- Approve or reject pending workflows.
- Resume execution from the saved workflow state.

### 3. Administrative Dashboard
- React-based dashboard.
- Authenticated administrator access.
- Workflow creation and monitoring.
- Pending approval management.
- Workflow history and status tracking.
- Backend APIs served by FastAPI.

### 4. Retrieval and Analytics
- PostgreSQL with pgvector.
- Gemini-based embeddings.
- Vector similarity search.
- Document parsing and ingestion utilities.
- Safe SQL analytics using a restricted database connection.

### 5. Security and Reliability
- Input guardrails and PII redaction.
- Prompt-injection screening.
- SQL query validation.
- Read-only database access for analytics.
- Query limits and execution safeguards.
- CSRF protection for dashboard operations.
- PostgreSQL-backed administrator sessions.
- Request tracing and structured workflow persistence.

### 6. MCP Integration
- MCP server and client modules.
- Tool-based access to trusted application data.
- Integration with the LangGraph workflow.

## Architecture

```text
                 React Dashboard
                       |
                       v
                  FastAPI API
                       |
          +------------+------------+
          |                         |
          v                         v
    Dashboard Auth             Workflow API
          |                         |
          v                         v
     PostgreSQL                LangGraph
                                    |
                 +------------------+------------------+
                 |                  |                  |
                 v                  v                  v
             Gemini             Order Lookup       Guardrails
                 |                  |                  |
                 +------------------+------------------+
                                    |
                                    v
                             Human Approval
                                    |
                                    v
                             Workflow Resume
                                    |
                                    v
                                PostgreSQL
```

## Technology Stack

| Category | Technology |
|---|---|
| Language | Python 3.12 |
| Frontend | React 19 |
| Frontend tooling | Vite 8 |
| Styling | Tailwind CSS 4 |
| Backend | FastAPI, Uvicorn |
| Workflow orchestration | LangGraph |
| LLM | Google Gemini |
| Tool integration | MCP |
| Database | PostgreSQL |
| Vector database | pgvector |
| Embeddings | Gemini embeddings |
| Document processing | pdfplumber |
| ML experiments | PyTorch, Transformers, DistilBERT, LoRA |
| Data science | scikit-learn |
| Testing | Pytest |
| Code quality | Ruff, ESLint |
| Observability | OpenTelemetry |
| Deployment | Docker, Render |
| CI | GitHub Actions |

## Project Structure

```text
waypoint/
â”œâ”€â”€ src/
â”‚   â””â”€â”€ waypoint/
â”‚       â”œâ”€â”€ __init__.py
â”‚       â”œâ”€â”€ agent.py
â”‚       â”œâ”€â”€ api.py
â”‚       â”œâ”€â”€ cache.py
â”‚       â”œâ”€â”€ cli.py
â”‚       â”œâ”€â”€ config.py
â”‚       â”œâ”€â”€ dashboard_api.py
â”‚       â”œâ”€â”€ dashboard_auth.py
â”‚       â”œâ”€â”€ data.py
â”‚       â”œâ”€â”€ db.py
â”‚       â”œâ”€â”€ embeddings.py
â”‚       â”œâ”€â”€ gemini_fallback.py
â”‚       â”œâ”€â”€ graph.py
â”‚       â”œâ”€â”€ guardrails.py
â”‚       â”œâ”€â”€ llm.py
â”‚       â”œâ”€â”€ mcp_client.py
â”‚       â”œâ”€â”€ mcp_server.py
â”‚       â”œâ”€â”€ memory.py
â”‚       â”œâ”€â”€ pdf_parser.py
â”‚       â”œâ”€â”€ runs.py
â”‚       â”œâ”€â”€ seed.py
â”‚       â”œâ”€â”€ sessions.py
â”‚       â”œâ”€â”€ sql_agent.py
â”‚       â”œâ”€â”€ tracing.py
â”‚       â””â”€â”€ vectors.py
â”œâ”€â”€ frontend/
â”‚   â””â”€â”€ src/
â”‚       â””â”€â”€ App.jsx
â”œâ”€â”€ tests/
â”œâ”€â”€ scripts/
â”œâ”€â”€ docs/
â”œâ”€â”€ data/
â”œâ”€â”€ results/
â”œâ”€â”€ Dockerfile
â”œâ”€â”€ render.yaml
â”œâ”€â”€ pyproject.toml
â””â”€â”€ README.md
```

## Local Setup

### Prerequisites

- Python 3.12
- Node.js 22 or compatible
- PostgreSQL with pgvector
- Google Gemini API key

### 1. Clone the repository

```bash
git clone https://github.com/Abhinav-515/waypoint.git
cd waypoint
```

### 2. Create and activate a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS / Linux:

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install the backend

```bash
python -m pip install --upgrade pip
python -m pip install -e .
```

### 4. Configure environment variables

Create a `.env` file in the project root.

Configure the required Gemini and PostgreSQL settings:

```text
GEMINI_API_KEY=your_gemini_api_key
DATABASE_URL=your_postgresql_connection_url
READONLY_DATABASE_URL=your_readonly_postgresql_connection_url
WAYPOINT_API_TOKEN=your_api_token
```

Use your own credentials and database connection strings.

Never commit `.env` files or secrets.

`DATABASE_URL` is used by the application database and workflow persistence.

`READONLY_DATABASE_URL` should point to a database connection configured with read-only permissions for analytics queries.

`WAYPOINT_API_TOKEN` is used for API Bearer authentication and dashboard login.

### 5. Initialize demo data

After configuring PostgreSQL and the environment:

```bash
python -m waypoint.seed
```

This initializes the sample customer and order data used by the demonstration workflows.

### 6. Install frontend dependencies

```bash
cd frontend
npm ci
npm run build
cd ..
```

### 7. Start the backend

```bash
python -m uvicorn waypoint.api:app --host 127.0.0.1 --port 8000
```

### 8. Start the frontend development server

Open another terminal:

```bash
cd frontend
npm run dev
```

The Vite development server proxies dashboard authentication and dashboard API requests to the FastAPI backend.

Open:

- Dashboard: http://localhost:5173
- Backend health: http://127.0.0.1:8000/health
- API documentation: http://127.0.0.1:8000/docs

For a production-style local deployment, build the frontend and run the FastAPI application. FastAPI serves the built frontend from the same origin.

## CLI and MCP

### Run the command-line workflow

Start an interactive refund workflow:

```bash
python -m waypoint.cli
```

Or supply a request and order ID:

```bash
python -m waypoint.cli "My blender arrived cracked, I want a refund please." A1001
```

The CLI:
- Validates and guards the request.
- Starts the LangGraph workflow.
- Retrieves the relevant order information.
- Pauses for approval when required.
- Accepts an interactive approval decision.
- Saves workflow status and output to PostgreSQL.

### Start the MCP server

```bash
python -m waypoint.mcp_server
```

The MCP server exposes application tools for compatible MCP clients.

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Service health check |
| POST | `/v1/workflows` | Create a workflow |
| GET | `/v1/workflows` | List workflows with optional status filtering |
| GET | `/v1/workflows/{thread_id}` | Retrieve workflow state |
| GET | `/v1/workflows/{thread_id}/audit` | Retrieve paginated workflow audit events |
| POST | `/v1/workflows/{thread_id}/approval` | Submit an approval decision |

### Authentication

The application uses `WAYPOINT_API_TOKEN` as its shared administrator credential.

- The workflow API uses Bearer-token authentication.
- Dashboard login accepts the same administrator token.
- After successful dashboard login, the server creates a PostgreSQL-backed session.
- Dashboard requests use an HTTP-only session cookie and CSRF protection.
- Sessions expire after eight hours.
- Logout revokes the server-side session.

The current implementation uses a shared administrator credential rather than individual user accounts or role-based authorization.

## Database and Persistence

PostgreSQL is used for application persistence and workflow state.

### LangGraph Checkpointing
- PostgreSQL-backed LangGraph checkpointer.
- Persistent workflow state.
- Workflow resume after interruptions.
- Human approval and rejection support.

### Application Tables
- `workflow_runs`: workflow identifiers, requests, order IDs, statuses, and results.
- `workflow_audit_events`: append-only lifecycle and decision events, with database timestamps and structured, allowlisted details.
- `admin_sessions`: hashed session and CSRF token values with expiration timestamps.
- Customer and order tables: trusted demo data.
- Document and memory tables: retrieval-related application data.

### Vector Search
- pgvector stores embedding vectors.
- Gemini embeddings are used for semantic retrieval.
- HNSW indexes support vector similarity search.

## AI Safety and Guardrails

Waypoint uses multiple layers of validation before performing sensitive operations.

### Input Guardrails
- PII detection and redaction.
- Prompt-injection screening.
- Input validation.
- Token-budget constraints.

### SQL Safety
- Restricted SQL execution.
- Single-SELECT query validation.
- Allowed-table restrictions.
- Read-only database connection.
- Query execution safeguards.
- Result limits and statement timeouts.

### Human Approval
- Sensitive refund actions require approval.
- The workflow pauses before proceeding.
- Approval or rejection resumes the saved workflow state.

## Machine Learning Experiments

Waypoint includes experiments comparing prompt-based intent classification with lightweight fine-tuned classification models.

### Intent Classification Benchmark

| Approach | Accuracy | Latency | Estimated Cost |
|---|---:|---:|---:|
| Base Gemini prompt | 95% | 1,759 ms | $0.043 |
| Optimized Gemini prompt | 100% | 2,962 ms | $0.075 |
| LoRA v1 | 75% | 64 ms | $0 |
| LoRA v2 | 95% | 53 ms | $0 |

**Benchmark context:**
- Prompt-based results use a fixed 20-case evaluation subset.
- LoRA experiments use a separate held-out evaluation set.
- LoRA v2 was improved after reviewing v1 classification errors.
- Latency and cost are experiment-specific measurements, not production guarantees.
- Zero-cost LoRA inference excludes model training and hardware costs.

### Training Dependencies

Optional machine learning dependencies can be installed with:

```bash
python -m pip install -e ".[ml]"
```

The optional dependencies include PyTorch, Transformers, PEFT, Datasets, scikit-learn, and Accelerate.

## Testing and Code Quality

Backend tests:

```bash
python -m pytest
```

Lint:

```bash
python -m ruff check .
```

Formatting check:

```bash
python -m ruff format --check .
```

Frontend build:

```bash
cd frontend
npm run build
```

The latest recorded backend test run completed with **139 passing tests**.

The repository also includes GitHub Actions CI for automated validation.

## Docker and Deployment

Waypoint uses a multi-stage Docker build.

### Frontend Build Stage
- Node.js 22.
- Installs frontend dependencies.
- Builds the React application.

### Backend Runtime Stage
- Python 3.12.
- Installs the Python package.
- Copies the compiled frontend assets into the backend image.
- Runs FastAPI with Uvicorn.

FastAPI serves both the backend API and the compiled React dashboard from the same origin in the deployed application.

### Staging Environment

https://waypoint-staging-ru1d.onrender.com

Deployment configuration:
- Docker-based Render service.
- PostgreSQL database hosted on Neon.
- Environment variables configured through the hosting dashboard.
- Manual deployment from the `master` branch.

Required environment configuration includes:

- `GEMINI_API_KEY`
- `DATABASE_URL`
- `READONLY_DATABASE_URL`
- `WAYPOINT_API_TOKEN`
- `COOKIE_SECURE`

The free Render instance may sleep after inactivity.

## Known Limitations

- Refund execution is simulated; no real payment provider is connected.
- Dashboard access uses a shared administrator credential rather than individual user accounts.
- Role-based authorization is not implemented.
- Gemini requests are subject to API quotas and availability.
- Some SQL error-recovery experiments have been validated offline and are not fully integrated into the deployed workflow.

## Roadmap

- Expand automated evaluation datasets.
- Add individual users and role-based authorization.
- Integrate a real payment-provider sandbox.
- Improve dashboard analytics and observability.
- Expand workflow monitoring and operational metrics.

## Author

**Abhinav Talluri**

- GitHub: https://github.com/Abhinav-515
- LinkedIn: https://www.linkedin.com/in/abhinavtalluri/

## Project Summary

Waypoint demonstrates practical AI engineering through:

- Stateful workflow orchestration with LangGraph.
- Full-stack application development with FastAPI and React.
- Persistent workflow execution with PostgreSQL.
- Retrieval and vector search with pgvector.
- AI safety guardrails and restricted SQL execution.
- Human-in-the-loop approval workflows.
- MCP-based tool integration.
- Machine learning experiments and evaluation.
- Docker-based deployment and automated testing.