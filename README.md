# Waypoint

A stateful assistant that answers document and analytics questions safely,
with human approval for risky actions.

## Setup
    python -m pip install -e .
    Add GEMINI_API_KEY to a .env file

## Run (interactive approval demo)
    python -m waypoint.cli
    python -m waypoint.cli "I want a refund" A1001

## MCP server
    python -m waypoint.mcp_server

## Test
    python -m pytest -v

## Persistence (Day 19)
Workflow state is stored in PostgreSQL instead of memory.

    Add DATABASE_URL to .env (postgresql+psycopg://user:password@localhost:5432/waypoint)

- `db.py` opens a LangGraph PostgreSQL checkpointer and creates its tables.
  A paused approval survives a process restart and can be resumed later.
- `runs.py` keeps a readable `workflow_runs` table: one row per request,
  with status (awaiting_approval, completed, rejected) and result.
- `tests/test_persistence.py` covers both, without calling the LLM.
