import json
import logging
import re

from sqlalchemy import create_engine, text

from waypoint.config import DATABASE_URL

engine = create_engine(DATABASE_URL)
logger = logging.getLogger(__name__)


class AuditEventConflictError(RuntimeError):
    """Raised when an audit event key is reused with different event data."""


DDL = """
create table if not exists workflow_runs (
    thread_id text primary key,
    request text not null,
    order_id text,
    status text not null,
    result text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
)
"""

AUDIT_DDL = """
create table if not exists workflow_audit_events (
    event_id bigserial primary key,
    thread_id text not null,
    event_key text not null,
    event_type text not null,
    order_id text,
    details jsonb not null default '{}'::jsonb,
    occurred_at timestamptz not null default now(),
    unique (thread_id, event_key)
)
"""

AUDIT_INDEX_DDL = """
create index if not exists workflow_audit_events_thread_order_idx
on workflow_audit_events (thread_id, occurred_at, event_id)
"""

AUDIT_IMMUTABILITY_FUNCTION_DDL = """
create or replace function prevent_workflow_audit_event_mutation()
returns trigger
language plpgsql
as $function$
begin
    raise exception 'workflow_audit_events are immutable';
end;
$function$
"""

AUDIT_IMMUTABILITY_TRIGGER_DDL = """
do $$
begin
    perform pg_advisory_xact_lock(
        hashtext('waypoint.workflow_audit_events.immutable_trigger')
    );
    if not exists (
        select 1
        from pg_trigger
        where tgname = 'workflow_audit_events_immutable'
          and tgrelid = 'workflow_audit_events'::regclass
          and not tgisinternal
    ) then
        execute 'create trigger workflow_audit_events_immutable
            before update or delete on workflow_audit_events
            for each row
            execute function prevent_workflow_audit_event_mutation()';
    end if;
end;
$$
"""

AUDIT_DETAIL_KEYS = {
    "workflow_request_received": {"source"},
    "workflow_intent_classified": {"source", "intent"},
    "order_lookup_started": {"source"},
    "order_lookup_completed": {"source", "outcome"},
    "source_amount_validation": {"source", "valid", "reason_code", "amount"},
    "draft_attempt_started": {"source", "attempt"},
    "draft_validation": {
        "source",
        "attempt",
        "amount_valid",
        "reason_valid",
        "outcome",
        "reason_code",
    },
    "approval_requested": {"source", "amount"},
    "approval_decision": {"source", "approved", "reason_code"},
    "workflow_blocked": {"source", "reason_code"},
    "workflow_failed": {"source", "reason_code"},
    "refund_simulation_started": {"source", "amount"},
    "workflow_outcome": {"source", "outcome", "reason_code"},
}

AUDIT_REQUIRED_DETAIL_KEYS = {
    "workflow_request_received": {"source"},
    "workflow_intent_classified": {"source", "intent"},
    "order_lookup_started": {"source"},
    "order_lookup_completed": {"source", "outcome"},
    "source_amount_validation": {"source", "valid", "reason_code"},
    "draft_attempt_started": {"source", "attempt"},
    "draft_validation": {
        "source",
        "attempt",
        "amount_valid",
        "reason_valid",
        "outcome",
        "reason_code",
    },
    "approval_requested": {"source", "amount"},
    "approval_decision": {"source", "approved", "reason_code"},
    "workflow_blocked": {"source", "reason_code"},
    "workflow_failed": {"source", "reason_code"},
    "refund_simulation_started": {"source", "amount"},
    "workflow_outcome": {"source", "outcome", "reason_code"},
}

AUDIT_REASON_CODES = {
    "already_refunded",
    "attempts_exhausted",
    "draft_amount_invalid",
    "draft_generation_failed",
    "draft_reason_invalid",
    "draft_valid",
    "graph_execution_failed",
    "invalid_source_amount",
    "lookup_failed",
    "missing_order_id",
    "order_not_found",
    "input_budget_exceeded",
    "prompt_injection_blocked",
    "request_validation_failed",
    "reviewer_approved",
    "reviewer_rejected",
    "source_amount_valid",
    "simulated_refund_completed",
    "support_completed",
    "workflow_completed",
    "workflow_service_unavailable",
}

AUDIT_OUTCOMES = {
    "already_refunded",
    "approved",
    "blocked",
    "completed",
    "failed",
    "found",
    "invalid_amount",
    "not_found",
    "rejected",
    "retry",
    "simulated_refund_completed",
    "support",
    "valid",
}

_AUDIT_AMOUNT_RE = re.compile(r"\d+\.\d{2}")

UPSERT = """
insert into workflow_runs (thread_id, request, order_id, status, result)
values (:thread_id, :request, :order_id, :status, :result)
on conflict (thread_id) do update
set status = excluded.status, result = excluded.result, updated_at = now()
"""


def init_runs_table():
    with engine.begin() as conn:
        conn.execute(text(DDL))
        conn.execute(text(AUDIT_DDL))
        conn.execute(text(AUDIT_INDEX_DDL))
        conn.execute(text(AUDIT_IMMUTABILITY_FUNCTION_DDL))
        conn.execute(text(AUDIT_IMMUTABILITY_TRIGGER_DDL))


def _validate_audit_details(event_type, details):
    allowed_keys = AUDIT_DETAIL_KEYS.get(event_type)
    if allowed_keys is None:
        raise ValueError(f"Unknown audit event type: {event_type}")
    if not isinstance(details, dict) or set(details) - allowed_keys:
        raise ValueError("Audit event details contain unsupported fields.")
    if not AUDIT_REQUIRED_DETAIL_KEYS[event_type] <= set(details):
        raise ValueError("Audit event details are missing required fields.")
    if details.get("source") not in {"api", "cli"}:
        raise ValueError("Audit event source must be 'api' or 'cli'.")
    if "intent" in details and details["intent"] not in {"refund", "support"}:
        raise ValueError("Audit intent is invalid.")
    if "outcome" in details and details["outcome"] not in AUDIT_OUTCOMES:
        raise ValueError("Audit outcome is invalid.")
    if "reason_code" in details and details["reason_code"] not in AUDIT_REASON_CODES:
        raise ValueError("Audit reason code is invalid.")
    for key in ("valid", "amount_valid", "reason_valid", "approved"):
        if key in details and type(details[key]) is not bool:
            raise ValueError(f"Audit field '{key}' must be a boolean.")
    if "attempt" in details and (
        type(details["attempt"]) is not int or details["attempt"] not in {1, 2, 3}
    ):
        raise ValueError("Audit attempt must be between 1 and 3.")
    if "amount" in details and (
        not isinstance(details["amount"], str)
        or _AUDIT_AMOUNT_RE.fullmatch(details["amount"]) is None
    ):
        raise ValueError("Audit amount must be a formatted monetary value.")


def append_audit_event(thread_id, event_key, event_type, order_id=None, details=None):
    if not thread_id or not event_key:
        raise ValueError("Audit thread ID and event key are required.")
    details = {} if details is None else details
    _validate_audit_details(event_type, details)
    insert_statement = text(
        """
        insert into workflow_audit_events
            (thread_id, event_key, event_type, order_id, details)
        values
            (:thread_id, :event_key, :event_type, :order_id, cast(:details as jsonb))
        on conflict (thread_id, event_key) do nothing
        returning event_id
        """
    )
    existing_statement = text(
        """
        select event_type, order_id, details
        from workflow_audit_events
        where thread_id = :thread_id and event_key = :event_key
        """
    )
    params = {
        "thread_id": thread_id,
        "event_key": event_key,
        "event_type": event_type,
        "order_id": order_id,
        "details": json.dumps(details),
    }
    with engine.begin() as conn:
        inserted = conn.execute(insert_statement, params).scalar_one_or_none()
        if inserted is not None:
            return True

        existing = (
            conn.execute(
                existing_statement,
                {"thread_id": thread_id, "event_key": event_key},
            )
            .mappings()
            .one_or_none()
        )
        if existing is None or (
            existing["event_type"] != event_type
            or existing["order_id"] != order_id
            or existing["details"] != details
        ):
            raise AuditEventConflictError(
                "Audit event key was reused with different event data."
            )
        return False


def list_audit_events(thread_id, limit=50, offset=0):
    if not 1 <= limit <= 100 or offset < 0:
        raise ValueError(
            "Audit pagination must use limit 1-100 and non-negative offset."
        )
    count_statement = text(
        "select count(*) from workflow_audit_events where thread_id = :thread_id"
    )
    events_statement = text(
        """
        select event_id, thread_id, event_key, event_type, order_id, details, occurred_at
        from workflow_audit_events
        where thread_id = :thread_id
        order by occurred_at, event_id
        limit :limit offset :offset
        """
    )
    with engine.connect() as conn:
        total = conn.execute(count_statement, {"thread_id": thread_id}).scalar_one()
        rows = (
            conn.execute(
                events_statement,
                {"thread_id": thread_id, "limit": limit, "offset": offset},
            )
            .mappings()
            .all()
        )
    return {"items": [dict(row) for row in rows], "total": total}


def persist_workflow_failure_best_effort(
    thread_id,
    request,
    order_id,
    source,
    *,
    save_summary,
    audit_writer,
    audit_order_id=None,
):
    try:
        save_summary(
            thread_id, request, order_id, "failed", "Workflow execution failed."
        )
    except Exception:  # noqa: BLE001
        logger.error(
            "Could not persist failed workflow summary for thread %s.", thread_id
        )

    try:
        audit_writer(
            thread_id,
            "workflow:failed",
            "workflow_failed",
            order_id=order_id if audit_order_id is None else audit_order_id,
            details={"source": source, "reason_code": "graph_execution_failed"},
        )
    except Exception:  # noqa: BLE001
        logger.error(
            "Could not persist workflow failure audit event for thread %s.", thread_id
        )


def save_run(thread_id, request, order_id, status, result=None):
    init_runs_table()
    params = {
        "thread_id": thread_id,
        "request": request,
        "order_id": order_id,
        "status": status,
        "result": result,
    }
    with engine.begin() as conn:
        conn.execute(text(UPSERT), params)


GET_RUN = """
select thread_id, request, order_id, status, result, created_at, updated_at
from workflow_runs
where thread_id = :thread_id
"""


def get_run(thread_id):
    init_runs_table()
    with engine.connect() as conn:
        row = conn.execute(text(GET_RUN), {"thread_id": thread_id}).mappings().first()
    return dict(row) if row is not None else None


LIST_RUNS = """
select thread_id, request, order_id, status, result, created_at, updated_at
from workflow_runs
where (cast(:status as text) is null or status = cast(:status as text))
order by created_at desc, thread_id desc
limit :limit offset :offset
"""

COUNT_RUNS = """
select count(*)
from workflow_runs
where (cast(:status as text) is null or status = cast(:status as text))
"""


def list_runs(limit=50, offset=0, status=None):
    init_runs_table()
    params = {"status": status, "limit": limit, "offset": offset}

    with engine.connect() as conn:
        total = conn.execute(text(COUNT_RUNS), {"status": status}).scalar_one()
        rows = conn.execute(text(LIST_RUNS), params).mappings().all()

    return {"items": [dict(row) for row in rows], "total": total}
