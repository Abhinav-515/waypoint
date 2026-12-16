import sys
import uuid
from contextlib import contextmanager
from typing import TypedDict

import pytest
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy import exc, text

from waypoint import runs
from waypoint.db import postgres_checkpointer
from waypoint.runs import (
    append_audit_event,
    engine,
    get_run,
    list_audit_events,
    save_run,
)


class Mini(TypedDict):
    value: str


def ask(state: Mini) -> dict:
    return {"value": interrupt("ok?")}


def build_mini(saver):
    b = StateGraph(Mini)
    b.add_node("ask", ask)
    b.add_edge(START, "ask")
    b.add_edge("ask", END)
    return b.compile(checkpointer=saver)


def cleanup_audit_thread(thread_id):
    with engine.begin() as conn:
        trigger_disabled = False
        try:
            conn.execute(
                text(
                    "alter table workflow_audit_events disable trigger "
                    "workflow_audit_events_immutable"
                )
            )
            trigger_disabled = True
            with conn.begin_nested():
                conn.execute(
                    text("delete from workflow_audit_events where thread_id = :t"),
                    {"t": thread_id},
                )
        finally:
            if trigger_disabled:
                active_exception = sys.exc_info()[0] is not None
                try:
                    conn.execute(
                        text(
                            "alter table workflow_audit_events enable trigger "
                            "workflow_audit_events_immutable"
                        )
                    )
                except Exception:
                    if not active_exception:
                        raise


def test_save_run_upserts_single_row():
    tid = "test-" + str(uuid.uuid4())
    try:
        save_run(tid, "req", "A1001", "awaiting_approval")
        save_run(tid, "req", "A1001", "completed", "done")
        with engine.connect() as conn:
            rows = conn.execute(
                text("select status, result from workflow_runs where thread_id = :t"),
                {"t": tid},
            ).fetchall()
        assert [tuple(r) for r in rows] == [("completed", "done")]
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("delete from workflow_runs where thread_id = :t"), {"t": tid}
            )


def test_checkpoint_tables_exist():
    with postgres_checkpointer() as saver, saver.conn.cursor() as cur:
        cur.execute("select tablename from pg_tables where schemaname = 'public'")
        names = {
            r[0] if not isinstance(r, dict) else r["tablename"] for r in cur.fetchall()
        }
    assert {"checkpoints", "checkpoint_blobs", "checkpoint_writes"} <= names


def test_paused_workflow_survives_new_connection():
    tid = "test-" + str(uuid.uuid4())
    cfg = {"configurable": {"thread_id": tid}}
    with postgres_checkpointer() as saver:
        build_mini(saver).invoke({"value": ""}, cfg)
    with postgres_checkpointer() as saver:
        graph = build_mini(saver)
        assert graph.get_state(cfg).next == ("ask",)
        assert graph.invoke(Command(resume="yes"), cfg)["value"] == "yes"
        saver.delete_thread(tid)


def test_get_run_returns_record_or_none():
    tid = "test-" + str(uuid.uuid4())
    try:
        assert get_run(tid) is None
        save_run(tid, "req", "A1001", "awaiting_approval", "pending")
        record = get_run(tid)
        assert record is not None
        assert record["thread_id"] == tid
        assert record["request"] == "req"
        assert record["order_id"] == "A1001"
        assert record["status"] == "awaiting_approval"
        assert record["result"] == "pending"
        assert record["created_at"] is not None
        assert record["updated_at"] is not None
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("delete from workflow_runs where thread_id = :t"), {"t": tid}
            )


def test_audit_events_are_idempotent_and_paginated():
    tid = "audit-" + str(uuid.uuid4())
    runs.init_runs_table()
    try:
        assert append_audit_event(
            tid,
            "workflow:request-received",
            "workflow_request_received",
            order_id="A1001",
            details={"source": "api"},
        )
        assert not append_audit_event(
            tid,
            "workflow:request-received",
            "workflow_request_received",
            order_id="A1001",
            details={"source": "api"},
        )
        assert append_audit_event(
            tid,
            "order-lookup:started",
            "order_lookup_started",
            order_id="A1001",
            details={"source": "api"},
        )

        first_page = list_audit_events(tid, limit=1, offset=0)
        second_page = list_audit_events(tid, limit=1, offset=1)

        assert first_page["total"] == 2
        assert len(first_page["items"]) == 1
        assert len(second_page["items"]) == 1
        assert first_page["items"][0]["event_key"] == "workflow:request-received"
        assert second_page["items"][0]["event_key"] == "order-lookup:started"
        assert first_page["items"][0]["event_id"] < second_page["items"][0]["event_id"]
        assert first_page["items"][0]["occurred_at"] is not None
        with engine.connect() as conn:
            index = conn.execute(
                text(
                    "select indexdef from pg_indexes "
                    "where tablename = 'workflow_audit_events' "
                    "and indexname = 'workflow_audit_events_thread_order_idx'"
                )
            ).scalar_one()
        assert "(thread_id, occurred_at, event_id)" in index
    finally:
        cleanup_audit_thread(tid)


def test_audit_immutability_trigger_exists_after_initialization():
    runs.init_runs_table()
    runs.init_runs_table()

    with engine.connect() as conn:
        exists = conn.execute(
            text(
                "select exists ("
                "select 1 from pg_trigger "
                "where tgrelid = 'workflow_audit_events'::regclass "
                "and tgname = 'workflow_audit_events_immutable' "
                "and not tgisinternal)"
            )
        ).scalar_one()

    assert exists


def test_audit_insert_succeeds_but_update_and_delete_are_rejected():
    tid = "audit-" + str(uuid.uuid4())
    runs.init_runs_table()
    try:
        assert append_audit_event(
            tid,
            "workflow:request-received",
            "workflow_request_received",
            order_id="A1001",
            details={"source": "api"},
        )
        event = list_audit_events(tid)["items"][0]

        with pytest.raises(exc.DBAPIError), engine.begin() as conn:
            conn.execute(
                text(
                    "update workflow_audit_events "
                    "set details = '{}'::jsonb where event_id = :event_id"
                ),
                {"event_id": event["event_id"]},
            )

        with pytest.raises(exc.DBAPIError), engine.begin() as conn:
            conn.execute(
                text("delete from workflow_audit_events where event_id = :event_id"),
                {"event_id": event["event_id"]},
            )

        assert list_audit_events(tid)["total"] == 1
    finally:
        cleanup_audit_thread(tid)


@pytest.mark.parametrize(
    ("event_type", "order_id", "details"),
    [
        ("order_lookup_started", "A1001", {"source": "api"}),
        ("workflow_request_received", "A1002", {"source": "api"}),
        ("workflow_request_received", "A1001", {"source": "cli"}),
    ],
)
def test_audit_event_key_conflicts_with_different_data(event_type, order_id, details):
    tid = "audit-" + str(uuid.uuid4())
    runs.init_runs_table()
    try:
        assert append_audit_event(
            tid,
            "workflow:request-received",
            "workflow_request_received",
            order_id="A1001",
            details={"source": "api"},
        )

        with pytest.raises(
            runs.AuditEventConflictError,
            match="reused with different event data",
        ):
            append_audit_event(
                tid,
                "workflow:request-received",
                event_type,
                order_id=order_id,
                details=details,
            )
    finally:
        cleanup_audit_thread(tid)


def test_audit_append_and_list_do_not_initialize_schema(monkeypatch):
    runs.init_runs_table()
    monkeypatch.setattr(
        runs,
        "init_runs_table",
        lambda: pytest.fail("audit operations must not execute schema DDL"),
    )
    tid = "audit-" + str(uuid.uuid4())
    try:
        assert append_audit_event(
            tid,
            "workflow:request-received",
            "workflow_request_received",
            details={"source": "api"},
        )
        assert list_audit_events(tid)["total"] == 1
    finally:
        cleanup_audit_thread(tid)


def test_audit_store_rejects_unallowlisted_details():
    with pytest.raises(ValueError, match="unsupported fields"):
        append_audit_event(
            "audit-invalid",
            "workflow:request-received",
            "workflow_request_received",
            details={"source": "api", "request": "customer text"},
        )


def test_audit_store_surfaces_database_errors(monkeypatch):
    class BrokenConnection:
        def execute(self, statement, params):
            raise exc.OperationalError("insert audit event", params, RuntimeError("db"))

    class BrokenEngine:
        @contextmanager
        def begin(self):
            yield BrokenConnection()

    monkeypatch.setattr(runs, "init_runs_table", lambda: None)
    monkeypatch.setattr(runs, "engine", BrokenEngine())

    with pytest.raises(exc.OperationalError):
        append_audit_event(
            "audit-failure",
            "workflow:request-received",
            "workflow_request_received",
            details={"source": "api"},
        )
