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
