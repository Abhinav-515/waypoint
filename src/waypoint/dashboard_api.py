from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from waypoint.dashboard_auth import require_dashboard_csrf, require_dashboard_session
from waypoint.runs import get_run, list_runs

router = APIRouter(
    prefix="/dashboard-api",
    tags=["dashboard-api"],
)


@router.get("/workflows")
def dashboard_workflows(
    session_id: Annotated[str, Depends(require_dashboard_session)],
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: str | None = Query(
        default=None,
        pattern="^(awaiting_approval|completed|rejected|blocked|failed)$",
    ),
):
    result = list_runs(limit=limit, offset=offset, status=status)

    return {
        "items": result["items"],
        "total": result["total"],
        "limit": limit,
        "offset": offset,
    }


@router.get("/workflows/{thread_id}")
def dashboard_workflow_detail(
    thread_id: str,
    session_id: Annotated[str, Depends(require_dashboard_session)],
):
    record = get_run(thread_id)

    if record is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Workflow not found.")

    return record


class DashboardWorkflowRequest(BaseModel):
    request: str = Field(min_length=1, max_length=12000)
    order_id: str | None = Field(default=None, max_length=128)


@router.post("/workflows", status_code=201)
def dashboard_create_workflow(
    payload: DashboardWorkflowRequest,
    session_id: Annotated[str, Depends(require_dashboard_csrf)],
):
    from waypoint.api import WorkflowRequest, create_workflow

    workflow_payload = WorkflowRequest(**payload.model_dump())
    return create_workflow(workflow_payload)


class DashboardApprovalRequest(BaseModel):
    approved: bool


@router.post("/workflows/{thread_id}/approval")
def dashboard_approve_workflow(
    thread_id: str,
    payload: DashboardApprovalRequest,
    session_id: Annotated[str, Depends(require_dashboard_csrf)],
):
    from waypoint.api import ApprovalRequest, approve_workflow

    approval_payload = ApprovalRequest(**payload.model_dump())
    return approve_workflow(thread_id, approval_payload)
