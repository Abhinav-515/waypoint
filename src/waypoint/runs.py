from sqlalchemy import create_engine, text

from waypoint.config import DATABASE_URL

engine = create_engine(DATABASE_URL)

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

UPSERT = """
insert into workflow_runs (thread_id, request, order_id, status, result)
values (:thread_id, :request, :order_id, :status, :result)
on conflict (thread_id) do update
set status = excluded.status, result = excluded.result, updated_at = now()
"""


def init_runs_table():
    with engine.begin() as conn:
        conn.execute(text(DDL))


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
