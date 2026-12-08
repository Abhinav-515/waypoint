import re
import time

from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from waypoint.config import MODEL_FAST, MODEL_SMART, READONLY_DATABASE_URL
from waypoint.gemini_fallback import mark_smart_exhausted, smart_available
from waypoint.llm import call_llm

ALLOWED_TABLES = {"customers", "orders"}
FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy|call|do|"
    r"execute|vacuum|analyze|set|reset|pg_sleep|pg_read_file|lo_import|lo_export)\b",
    re.IGNORECASE,
)

_engine = None


def ro_engine():
    global _engine
    if _engine is None:
        if not READONLY_DATABASE_URL:
            raise RuntimeError(
                "READONLY_DATABASE_URL is not set. Run the read-only role step."
            )
        _engine = create_engine(READONLY_DATABASE_URL)
    return _engine


def get_schema():
    """Return the allowed tables and columns as plain text for the prompt."""
    q = text("""select table_name, column_name, data_type from information_schema.columns
                where table_schema = 'public' and table_name = any(:t)
                order by table_name, ordinal_position""")
    tables = {}
    with ro_engine().connect() as conn:
        for name, col, typ in conn.execute(q, {"t": sorted(ALLOWED_TABLES)}):
            tables.setdefault(name, []).append(f"{col} {typ}")
    return "\n".join(f"{n}({', '.join(cols)})" for n, cols in tables.items())


def validate_sql(sql):
    """Return the cleaned SQL, or raise ValueError explaining why it is unsafe."""
    s = sql.strip().rstrip(";").strip()
    if not s:
        raise ValueError("Empty query.")
    if ";" in s:
        raise ValueError("Only one statement is allowed.")
    if "--" in s or "/*" in s:
        raise ValueError("SQL comments are not allowed.")
    if not re.match(r"^(select|with)\b", s, re.IGNORECASE):
        raise ValueError("Only SELECT queries are allowed.")
    bad = FORBIDDEN.search(s)
    if bad:
        raise ValueError(f"Forbidden keyword: {bad.group(0)}")
    used = set(re.findall(r"\b(?:from|join)\s+([a-zA-Z_][\w.]*)", s, re.IGNORECASE))
    outside = {u for u in used if u.lower() not in ALLOWED_TABLES}
    if outside:
        raise ValueError(f"Table not allowed: {sorted(outside)}")
    return s


def dry_run(sql):
    """Plan the query with EXPLAIN without running it. Raises on SQL errors."""
    with ro_engine().connect() as conn:
        conn.execute(text("EXPLAIN " + sql))


class SQLQuery(BaseModel):
    sql: str


PROMPT = """You write PostgreSQL SELECT queries for an analytics assistant.
Database schema:
{schema}

Rules:
- Return exactly one SELECT statement. No comments, no semicolons.
- Use only the tables and columns listed above.
- orders.status values are: delivered, shipped, refunded.
- Question: {question}
{retry}"""


def generate_sql(question, previous=None, error=None):
    retry = ""
    if previous and error:
        retry = f"Your previous query was:\n{previous}\nIt failed with: {error}\nWrite a corrected query."
    prompt = PROMPT.format(schema=get_schema(), question=question, retry=retry)
    return _ask(prompt).sql


def run_query(sql, limit=100):
    with ro_engine().connect() as conn:
        result = conn.execute(text(f"select * from ({sql}) as q limit {int(limit)}"))
        return list(result.keys()), [tuple(r) for r in result.fetchall()]


def answer_question(question, max_tries=3):
    previous = error = None
    attempts = []
    for _ in range(max_tries):
        sql = generate_sql(question, previous, error)
        try:
            clean = validate_sql(sql)
            dry_run(clean)
            columns, rows = run_query(clean)
            attempts.append({"sql": sql, "error": None})
            return {
                "ok": True,
                "sql": clean,
                "columns": columns,
                "rows": rows,
                "attempts": attempts,
            }
        except (ValueError, SQLAlchemyError) as exc:
            error = str(getattr(exc, "orig", exc)).splitlines()[0]
            previous = sql
            attempts.append({"sql": sql, "error": error})
    return {
        "ok": False,
        "sql": previous,
        "columns": [],
        "rows": [],
        "attempts": attempts,
    }


def _ask(prompt):
    """Call Gemini, retrying on 503 and falling back to the fast model."""
    last = None
    models = (MODEL_SMART, MODEL_FAST) if smart_available() else (MODEL_FAST,)
    for model in models:
        for wait in (0, 5, 15):
            time.sleep(wait)
            try:
                return call_llm(prompt, model, schema=SQLQuery)
            except Exception as exc:
                msg = str(exc)
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    if model == MODEL_SMART:
                        mark_smart_exhausted()
                    last = exc
                    break
                if "503" not in msg and "UNAVAILABLE" not in msg:
                    raise
                last = exc
    raise last
