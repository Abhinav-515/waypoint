# Waypoint Support & Refund Workflow API

**Design status:** Proposed
**Sprint:** Days 28–30
**Design day:** Day 28
**Implementation target:** Day 29
**Deployment target:** Day 30

## 1. Objective

Expose the existing Waypoint LangGraph support and refund workflow through
a REST API built with FastAPI.

The API must support:
- Starting a customer-support or refund workflow.
- Persisting workflow state across application restarts.
- Retrieving the current workflow status.
- Approving or rejecting a pending refund.
- Applying input validation and existing guardrails.

Refund issuance remains simulated. No real financial transaction is performed.

## 2. Scope

### In scope
- FastAPI application and lifecycle management.
- PostgreSQL-backed LangGraph checkpointing.
- Workflow creation, status retrieval and approval endpoints.
- Request and response validation using Pydantic.
- Consistent HTTP error responses.
- API integration and edge-case tests.

### Out of scope
- Real payment gateway integration.
- Authentication and authorization implementation.
- Changes to the SQL/document analytics assistant.
- New MCP tools or order-management functionality.
- Production deployment configuration.

The service must remain internal until authentication and authorization
are implemented and reviewed.

## 3. Existing architecture

The API will reuse the existing project components:

- `waypoint.graph`: LangGraph state machine and approval interrupt.
- `waypoint.db`: PostgreSQL checkpointer.
- `waypoint.mcp_client`: MCP order lookup.
- `waypoint.mcp_server`: order and customer tools.
- `waypoint.guardrails`: input screening and PII redaction.
- `waypoint.runs`: workflow run status persistence.
- `waypoint.llm`: Gemini model calls.
- `waypoint.tracing`: OpenTelemetry spans.

FastAPI must orchestrate these components rather than duplicate their logic.

## 4. High-level request flow

1. Client submits a support or refund request.
2. API validates the request and generates a UUID thread ID.
3. Input guardrails screen the request.
4. LangGraph executes using the PostgreSQL checkpointer.
5. The graph either completes or pauses for human approval.
6. API persists the corresponding workflow status.
7. Client receives the thread ID and current status.
8. For pending refunds, a reviewer submits an approval decision.
9. LangGraph resumes using the same thread ID.
10. Final status and result are persisted and returned.

## 5. API contracts

Base path: `/v1`

### 5.1 Health check

**GET /health**

Purpose: Report application availability.

Success response: HTTP 200

    {
      "status": "ok",
      "service": "waypoint"
    }

The health endpoint should not expose credentials, database URLs or internal
infrastructure details.

### 5.2 Create workflow

**POST /v1/workflows**

Request:

    {
      "request": "My blender arrived damaged. I want a refund.",
      "order_id": "A1001"
    }

Validation:
- `request` is required and must not be blank.
- `order_id` is optional; support requests may omit it.
- Input must pass existing guardrails.
- Request size must be bounded.

The graph determines whether the request is a support or refund request.
If classification selects the refund path and `order_id` is missing or
blank, the workflow must stop before calling the MCP order lookup tool.
Persist the workflow with status `blocked` and return HTTP 422 with a
safe message stating that an order ID is required. Do not attempt an
empty order lookup or proceed to refund drafting.

Success response: HTTP 200

    {
      "thread_id": "generated-uuid",
      "status": "awaiting_approval",
      "result": null,
      "approval_required": true
    }

Possible workflow statuses:
- `awaiting_approval`
- `completed`
- `rejected`
- `blocked`
- `failed`

The exact status is determined by the graph outcome. A refund request
without an order ID is a blocked workflow and returns HTTP 422; it is
not treated as a successful workflow creation.

### 5.3 Retrieve workflow

**GET /v1/workflows/{thread_id}**

Purpose: Retrieve the latest workflow state.

Success response:

    {
      "thread_id": "existing-uuid",
      "status": "awaiting_approval",
      "approval_required": true,
      "result": null
    }

Unknown workflow IDs return HTTP 404.

A completed workflow must not be reported as awaiting approval.

### 5.4 Submit approval decision

**POST /v1/workflows/{thread_id}/approval**

Request:

    {
      "approved": true
    }

Success response:

    {
      "thread_id": "existing-uuid",
      "status": "completed",
      "result": "Refund of $49.99 issued (simulated)."
    }

For rejection:

    {
      "approved": false
    }

Expected result:

    {
      "status": "rejected",
      "result": "Refund rejected by reviewer. No money moved."
    }

Approval is valid only when the graph is paused at its human approval
interrupt. Invalid or repeated decisions must not resume a completed graph.

### 5.5 Retrieve workflow audit events

**GET /v1/workflows/{thread_id}/audit**

Requires the existing Bearer-token authentication. Supports `limit` (1-100,
default 50) and non-negative `offset` pagination. Events are ordered by
database timestamp and event ID; an unknown thread ID returns HTTP 404.

The endpoint returns structured lifecycle events only. It does not expose
customer requests, prompts, generated drafts or generated reasons.

## 6. Workflow state, audit and persistence

- Generate a unique UUID for each workflow.
- Use the UUID as LangGraph's configurable `thread_id`.
- Use `PostgresSaver` for graph checkpoints.
- Use `workflow_runs` for readable workflow status and result.
- Use append-only `workflow_audit_events` for lifecycle and decision history.
- Persist state transitions after graph execution and approval.
- Retrieve state from the checkpointer when resuming a workflow.
- Never generate a new thread ID when continuing an existing workflow.

The existing graph is the source of workflow execution state.
The run table provides the current readable workflow status; audit events
provide an ordered lifecycle history. Audit events use database-generated
timestamps and event IDs, with a unique `(thread_id, event_key)` constraint
for idempotent writes across graph replays. The event table is additive and
does not replace workflow summaries or LangGraph checkpoints.

Audit details contain only allowlisted metadata and fixed reason codes.
Requests, prompts, drafts, generated reasons, tool response bodies and
exception messages are not copied into audit events. Audit writes are
synchronous; a persistence failure propagates and stops workflow progress.

The existing CLI generates UUID thread IDs, saves `awaiting_approval` before waiting for a decision, and saves `completed` or `rejected` after resuming the graph. The API should preserve this lifecycle.



## 7. Security and trust boundaries

### Untrusted inputs
Customer requests, order identifiers and approval decisions are untrusted.

### Trusted data
Order amounts must come from the MCP order lookup, not customer-provided
amounts.

### Guardrails
- Apply `guard_input` before invoking the workflow.
- Reject prompt-injection attempts.
- Enforce the existing estimated token budget.
- Redact supported PII before persistence and model processing.
- Do not expose raw model prompts or internal exceptions.

### Approval security
The approval endpoint represents a privileged operation.
A production deployment must authenticate reviewers and authorize them
to approve the relevant workflow.

Until that capability exists, the API must remain restricted to a trusted
internal environment.

### Infrastructure security
- Keep API keys and database credentials in environment variables.
- Never commit `.env` files or secrets.
- Do not expose database or MCP internals through API responses.
- Restrict database permissions according to the operation.

## 8. Error handling

| Scenario | Expected HTTP status |
|---|---:|
| Invalid request body | 422 |
| Blank request | 422 |
| Refund classified but order ID is missing or blank | 422; workflow is blocked and MCP is not called |
| Prompt injection blocked | 400 |
| Guardrail token budget exceeded | 413 |
| Unknown workflow ID | 404 |
| Workflow not awaiting approval | 409 |
| Invalid approval payload | 422 |
| Database unavailable | 503 |
| Unexpected internal failure | 500 |

Error responses should use a consistent structure:

    {
      "error": {
        "code": "WORKFLOW_NOT_FOUND",
        "message": "The requested workflow was not found."
      }
    }

Internal stack traces, credentials and sensitive data must never be returned.

## 9. Operational requirements

- Initialize the PostgreSQL checkpointer through FastAPI lifespan management.
- Account for `runs.py` creating its SQLAlchemy engine at module import; database configuration must be validated before application startup.
- Close database resources during application shutdown.
- Initialize OpenTelemetry using the existing tracing module.
- Log workflow IDs and status transitions without logging sensitive request text.
- Apply bounded request sizes and timeouts.
- Keep synchronous graph execution in synchronous FastAPI route handlers or an explicit worker thread; do not run blocking graph calls directly inside an async event loop.
- Expose `/health` for deployment health checks.

Authentication, rate limiting and production observability export must be
verified before external exposure.

## 10. Edge-case test plan

### Request validation
- Missing request.
- Empty or whitespace-only request.
- Refund request classified without an order ID; verify the workflow is blocked before MCP lookup.
- Support request without an order ID; verify the support path completes without MCP lookup.
- Invalid UUID.
- Oversized request.
- Prompt-injection attempt.
- PII redaction before persistence.

### Workflow execution
- Successful support request.
- Refund request requiring approval.
- Unknown order.
- Already-refunded order.
- Invalid refund draft and retry exhaustion.
- LLM provider failure.
- MCP tool failure.

### Approval lifecycle
- Approve a pending refund.
- Reject a pending refund.
- Approve an unknown workflow.
- Approve a workflow that has already completed.
- Submit duplicate approval decisions.
- Resume a pending approval after application restart.
- Verify the amount comes from trusted order data.

### Infrastructure
- Database unavailable at startup.
- Database failure during execution.
- Application shutdown closes resources.
- Health endpoint does not expose secrets.
- Unexpected exceptions return sanitized errors.

## 11. Acceptance criteria

Day 29 implementation is ready for review when:

1. All four API routes have documented contracts.
2. Workflow state is persisted using PostgreSQL.
3. Approval resumes the original LangGraph thread.
4. Existing graph and guardrail behavior remains intact.
5. Invalid and duplicate approval requests are handled safely.
6. API tests run without real Gemini calls.
7. Existing project tests continue passing.
8. Ruff checks and formatting checks pass.

Day 30 staging release additionally requires deployment validation,
load testing, regression evaluation and operational documentation.

## 12. Known limitations

- Refund issuance is simulated.
- Authentication and reviewer authorization are not implemented.
- OpenTelemetry export requires an external collector configuration.
- MCP order data currently comes from the project's local sample data.
- Production rate limiting and deployment hardening remain future work.
