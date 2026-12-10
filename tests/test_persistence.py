import uuid
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy import text

from waypoint.db import postgres_checkpointer
from waypoint.runs import engine, get_run, save_run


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
