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
