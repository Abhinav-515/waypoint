from contextlib import contextmanager

from langgraph.checkpoint.postgres import PostgresSaver

from waypoint.config import PSYCOPG_URL


@contextmanager
def postgres_checkpointer():
    """Open a PostgreSQL-backed LangGraph checkpointer, creating its tables if needed."""
    with PostgresSaver.from_conn_string(PSYCOPG_URL) as saver:
        saver.setup()
        yield saver
