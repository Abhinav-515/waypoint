# Waypoint demo script (Sprint 2: Days 19-21)

Run every command from `C:\Users\lenovo\waypoint` with the virtual environment active.
PostgreSQL must be running. If you repeat Demo 1, change the thread id `demo-restart` to a new name.

## Demo 1: a paused approval survives a restart

Run A starts a refund and pauses at human approval, then its process exits:

```powershell
@'
from waypoint.db import postgres_checkpointer
from waypoint.graph import build_graph

with postgres_checkpointer() as saver:
    graph = build_graph(saver)
    cfg = {"configurable": {"thread_id": "demo-restart"}}
    graph.invoke({"request": "My blender arrived cracked, I want a refund please.", "order_id": "A1001", "attempts": 0}, cfg)
    print("paused at:", graph.get_state(cfg).next)
'@ | .\.venv\Scripts\python.exe -
```

Run B is a new process. It finds the paused workflow in PostgreSQL and resumes it:

```powershell
@'
from langgraph.types import Command
from waypoint.db import postgres_checkpointer
from waypoint.graph import build_graph

with postgres_checkpointer() as saver:
    graph = build_graph(saver)
    cfg = {"configurable": {"thread_id": "demo-restart"}}
    print("found paused state:", graph.get_state(cfg).next)
    print("FINAL:", graph.invoke(Command(resume={"approved": True}), cfg)["result"])
'@ | .\.venv\Scripts\python.exe -
```

Expected: both runs show `('human_approval',)`, then `Refund of $49.99 issued (simulated).`

## Demo 2: one agent, document questions and SQL analytics

The policy text lives in the `doc_chunks` table. The router sends each question to document search or SQL:

```powershell
@'
from waypoint.agent import ask

for q in ["How long does express shipping take?", "How many orders are currently shipped?"]:
    r = ask(q)
    print(q, "->", r["route"], r["answer"], r["detail"])
'@ | .\.venv\Scripts\python.exe -
```

Expected: the first question routes to `docs` (1 to 2 business days). The second routes to `sql` and returns `[(2,)]`.

## Demo 3: unsafe SQL is blocked (offline, no Gemini)

```powershell
@'
from waypoint.sql_agent import validate_sql

for sql in ["delete from orders", "select 1; drop table orders", "select * from workflow_runs"]:
    try:
        validate_sql(sql)
    except ValueError as e:
        print("BLOCKED:", sql, "->", e)
'@ | .\.venv\Scripts\python.exe -
```

Expected: all three are blocked. Even if one got through, the database role `waypoint_ro` can only SELECT from `customers` and `orders` and runs read-only sessions.

## Run the tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Expected: 122 passed (latest local full-suite result). None of the tests call Gemini.

## Demo 4: Support and refund workflow API (Day 29)

Start the API in a separate terminal. Generate a temporary local token first:

    $env:WAYPOINT_API_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
    Write-Host $env:WAYPOINT_API_TOKEN
    python -m uvicorn waypoint.api:app --host 127.0.0.1 --port 8000

Copy the generated token for use in the client terminal. Do not commit or share it.

Check health:

    Invoke-RestMethod http://127.0.0.1:8000/health

Create a refund workflow:

    $headers = @{ Authorization = "Bearer <paste-the-generated-token>" }
    $body = @{ request = "I want a refund"; order_id = "A1001" } | ConvertTo-Json
    $run = Invoke-RestMethod -Uri http://127.0.0.1:8000/v1/workflows -Method Post -Headers $headers -ContentType "application/json" -Body $body
    $run

Inspect its status:

    Invoke-RestMethod "http://127.0.0.1:8000/v1/workflows/$($run.thread_id)" -Headers $headers

Approve the pending workflow:

    $approval = @{ approved = $true } | ConvertTo-Json
    Invoke-RestMethod -Uri "http://127.0.0.1:8000/v1/workflows/$($run.thread_id)/approval" -Method Post -Headers $headers -ContentType "application/json" -Body $approval

Expected: the workflow completes and reports a simulated refund. No real payment is transferred.

Open `http://127.0.0.1:8000/docs` for interactive API documentation.

Security note: workflow endpoints require a Bearer token. `/health` is public. This is shared-token authentication, not per-user authorization. Keep the token secret and use test data only.
