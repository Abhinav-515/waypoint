import os
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from langgraph.types import Command
from pydantic import BaseModel, Field

from waypoint.dashboard_api import router as dashboard_api_router
from waypoint.dashboard_auth import router as dashboard_auth_router
from waypoint.db import postgres_checkpointer
from waypoint.graph import build_graph
from waypoint.guardrails import (
    BudgetExceeded,
    GuardrailError,
    PromptInjectionDetected,
    guard_input,
)
from waypoint.runs import get_run, init_runs_table, list_runs, save_run
from waypoint.tracing import setup_tracing


class WorkflowRequest(BaseModel):
    request: str = Field(min_length=1, max_length=12000)
    order_id: str | None = Field(default=None, max_length=128)


class ApprovalRequest(BaseModel):
    approved: bool


class WorkflowResponse(BaseModel):
    thread_id: str
    status: str
    result: str | None = None


class WorkflowRecord(WorkflowResponse):
    request: str
    order_id: str | None = None
    created_at: datetime
    updated_at: datetime


class WorkflowListResponse(BaseModel):
    items: list[WorkflowRecord]
    total: int
    limit: int
    offset: int


security = HTTPBearer(auto_error=False)


def require_api_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(security)],
) -> None:
    expected_token = os.getenv("WAYPOINT_API_TOKEN")

    if not expected_token:
        raise HTTPException(
            status_code=503,
            detail="API authentication is not configured.",
        )

    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not secrets.compare_digest(credentials.credentials, expected_token)
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_tracing("waypoint-api")
    init_runs_table()
    with postgres_checkpointer() as saver:
        app.state.graph = build_graph(saver)
        yield
        app.state.graph = None


app = FastAPI(
    title="Waypoint Support and Refund API",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(dashboard_auth_router)
app.include_router(dashboard_api_router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "waypoint"}


@app.post(
    "/v1/workflows",
    response_model=WorkflowResponse,
    status_code=201,
    dependencies=[Depends(require_api_token)],
)
def create_workflow(payload: WorkflowRequest):
    thread_id = str(uuid.uuid4())

    try:
        guarded = guard_input(payload.request)
    except PromptInjectionDetected:
        raise HTTPException(
            status_code=400, detail="Request blocked by security checks."
        )
    except BudgetExceeded:
        raise HTTPException(
            status_code=413, detail="Request exceeds the allowed input budget."
        )
    except GuardrailError:
        raise HTTPException(status_code=400, detail="Request failed validation.")

    request = guarded.text
    order_id = payload.order_id.strip() if payload.order_id else None
    graph = getattr(app.state, "graph", None)
    if graph is None:
        raise HTTPException(status_code=503, detail="Workflow service is unavailable.")

    config = {"configurable": {"thread_id": thread_id}}

    graph.invoke(
        {"request": request, "order_id": order_id, "attempts": 0},
        config,
    )
    snapshot = graph.get_state(config)
    values = snapshot.values

    if values.get("blocked"):
        status = "blocked"
        result = values.get("result")
    elif snapshot.next:
        status = "awaiting_approval"
        result = values.get("draft")
    else:
        status = "completed"
        result = values.get("result") or values.get("draft")

    save_run(thread_id, request, order_id, status, result)

    if status == "blocked":
        raise HTTPException(
            status_code=422,
            detail={"thread_id": thread_id, "status": status, "result": result},
        )

    return WorkflowResponse(thread_id=thread_id, status=status, result=result)


@app.get(
    "/v1/workflows",
    response_model=WorkflowListResponse,
    dependencies=[Depends(require_api_token)],
)
def read_workflows(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: str | None = Query(
        default=None,
        pattern="^(awaiting_approval|completed|rejected|blocked)$",
    ),
):
    result = list_runs(limit=limit, offset=offset, status=status)

    return WorkflowListResponse(
        items=result["items"],
        total=result["total"],
        limit=limit,
        offset=offset,
    )


@app.get(
    "/v1/workflows/{thread_id}",
    response_model=WorkflowRecord,
    dependencies=[Depends(require_api_token)],
)
def read_workflow(thread_id: str):
    record = get_run(thread_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Workflow not found.")

    return WorkflowRecord(**record)


@app.post(
    "/v1/workflows/{thread_id}/approval",
    response_model=WorkflowResponse,
    dependencies=[Depends(require_api_token)],
)
def approve_workflow(thread_id: str, payload: ApprovalRequest):
    record = get_run(thread_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Workflow not found.")

    if record["status"] != "awaiting_approval":
        raise HTTPException(
            status_code=409,
            detail="Workflow is not awaiting approval.",
        )

    graph = getattr(app.state, "graph", None)
    if graph is None:
        raise HTTPException(status_code=503, detail="Workflow service is unavailable.")

    config = {"configurable": {"thread_id": thread_id}}
    graph.invoke(
        Command(resume={"approved": payload.approved}),
        config,
    )

    snapshot = graph.get_state(config)
    result = snapshot.values.get("result")
    status = "completed" if payload.approved else "rejected"

    save_run(
        thread_id,
        record["request"],
        record["order_id"],
        status,
        result,
    )

    return WorkflowResponse(
        thread_id=thread_id,
        status=status,
        result=result,
    )


frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"

if frontend_dist.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=frontend_dist, html=True),
        name="frontend",
    )
