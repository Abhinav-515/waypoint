# Edge-Case Test Plan - Waypoint Support and Refund API

## 1. Purpose

Define the acceptance tests for the Support & Refund Workflow API planned for Day 29. These tests cover request validation, workflow execution, approval safety, persistence, security, and operational failures.

The API is not implemented yet. Existing graph behavior should be reused and API-specific tests added as implementation proceeds.

## 2. Test strategy

- Use FastAPI TestClient for HTTP contract tests.
- Use InMemorySaver and fake dependencies for isolated workflow tests.
- Mock MCP responses; tests must not issue real refunds or depend on external services.
- Use a dedicated PostgreSQL test database for persistence integration tests.
- Never place real credentials or personal customer data in fixtures.
- Verify both HTTP responses and persisted workflow state.

## 3. API contract tests

| ID | Scenario | Expected behavior |
|---|---|---|
| API-01 | GET /health when dependencies are healthy | HTTP 200 with a healthy status |
| API-02 | Create workflow with valid request | Workflow is created and receives a UUID thread ID |
| API-03 | Create workflow with missing request | HTTP 422 |
| API-04 | Create workflow with empty request | HTTP 422 |
| API-05 | Create workflow with whitespace-only request | HTTP 422 |
| API-06 | Create workflow with malformed order ID | HTTP 422 if order ID format is constrained |
| API-07 | Get workflow using an unknown thread ID | HTTP 404 |
| API-08 | Get workflow using malformed thread ID | HTTP 422 |
| API-09 | Submit approval for an unknown thread ID | HTTP 404 |
| API-10 | Submit approval with missing decision | HTTP 422 |
| API-11 | Submit approval with a non-boolean decision | HTTP 422 |
| API-12 | Submit approval for a workflow not awaiting approval | HTTP 409 |
| API-13 | Request is classified as a refund but has no order ID | HTTP 422; workflow is persisted as blocked and MCP is not called |

## 4. Guardrail and privacy tests

| ID | Scenario | Expected behavior |
|---|---|---|
| SEC-01 | Prompt injection detected in request | HTTP 400; graph is not invoked |
| SEC-02 | Request exceeds token budget | HTTP 413; graph is not invoked |
| SEC-03 | Request contains email or phone number | PII is redacted before persistence and processing |
| SEC-04 | Workflow result contains PII | PII is redacted before API response and persistence |
| SEC-05 | Prompt injection attempt contains customer-supplied refund amount | Customer-supplied amount is never trusted |
| SEC-06 | Error occurs inside graph or MCP | Response does not expose stack traces, credentials, or internal details |
| SEC-07 | Logs and traces are generated | No raw customer prompts, PII, or sensitive MCP arguments are recorded |

## 5. Workflow behavior tests

| ID | Scenario | Expected behavior |
|---|---|---|
| WF-01 | Valid support request | Support workflow completes without refund lookup |
| WF-02 | Valid refund request for eligible order | Workflow pauses for human approval |
| WF-03 | Refund request for unknown order | Workflow returns a safe not-found result |
| WF-04 | Refund request for already-refunded order | No second refund is issued |
| WF-05 | Refund request with an invalid generated draft | Existing retry limit is enforced |
| WF-06 | Approve a pending refund | Workflow resumes and records simulated completion |
| WF-07 | Reject a pending refund | Workflow resumes and records rejection; no refund is issued |
| WF-08 | User supplies a different refund amount | Trusted order data determines the amount |
| WF-09 | Workflow resumes with the same thread ID | Existing checkpoint state is reused |
| WF-10 | Workflow is interrupted for approval | Status is recorded as awaiting_approval |
| WF-11 | Support request without an order ID | Support workflow completes without calling MCP |
| WF-12 | Refund request without or with a blank order ID | Workflow is blocked before MCP lookup; no refund draft is created |

## 6. Persistence and consistency tests

| ID | Scenario | Expected behavior |
|---|---|---|
| DB-01 | Create workflow | Run record and graph checkpoint use the same thread ID |
| DB-02 | Workflow awaits approval | Run record status is awaiting_approval |
| DB-03 | Workflow is approved | Run record status becomes completed |
| DB-04 | Workflow is rejected | Run record status becomes rejected |
| DB-05 | Workflow status is requested | API retrieves the corresponding run record |
| DB-06 | Database is unavailable at startup | Application fails safely and does not report healthy |
| DB-07 | Database fails during workflow persistence | API returns a safe server error; no false success is reported |
| DB-08 | Two different workflows execute | Their thread IDs and persisted states remain isolated |

## 7. Approval safety and concurrency tests

| ID | Scenario | Expected behavior |
|---|---|---|
| APR-01 | Approval submitted for pending workflow | Workflow resumes exactly once |
| APR-02 | Approval submitted twice | Second submission is rejected or treated idempotently; no duplicate action |
| APR-03 | Approval submitted after rejection | HTTP 409; no further action |
| APR-04 | Rejection submitted after approval | HTTP 409; completed workflow is not changed |
| APR-05 | Concurrent approval decisions | Only one decision is accepted |
| APR-06 | Approval decision is missing or invalid | Workflow remains paused |

## 8. Operational tests

| ID | Scenario | Expected behavior |
|---|---|---|
| OPS-01 | Graph execution raises an unexpected exception | Safe HTTP 500 response and failure is logged |
| OPS-02 | MCP service is unavailable | Workflow fails safely without inventing order details |
| OPS-03 | Slow workflow execution | Server remains responsive to health checks |
| OPS-04 | OpenTelemetry endpoint is not configured | Application still starts; tracing remains optional |
| OPS-05 | Tracing endpoint is configured | Spans are exported without sensitive payloads |
| OPS-06 | Application restarts with a pending workflow | Persisted checkpoint remains available for recovery |

## 9. Acceptance criteria

- All existing graph tests continue to pass.
- All API contract and guardrail tests pass.
- Approval and rejection cannot trigger duplicate simulated actions.
- Workflow state and operational records use consistent thread IDs.
- Status retrieval works for known workflows and returns 404 for unknown IDs.
- No sensitive customer data or internal exception details leak through responses, logs, or traces.
- Database and MCP failures never produce a false success response.
- Ruff and formatting checks pass.
- Golden-dataset evaluation remains above the project's established regression threshold.

## 10. Known limitations

- Refund execution is simulated; no payment provider is connected.
- Authentication and authorization are not implemented. The API must remain internal and must not be exposed publicly until access controls are added.
- PostgreSQL integration tests require a dedicated test database.
- Load-test thresholds and deployment environment must be defined before staging release.
- Approval concurrency guarantees must be verified against the selected persistence and locking strategy.
