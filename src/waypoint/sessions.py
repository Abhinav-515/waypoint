import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from waypoint.runs import engine

SESSION_TTL = timedelta(hours=8)

DDL = """
create table if not exists admin_sessions (
    session_hash text primary key,
    csrf_hash text not null,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null
)
"""


def hash_value(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def init_sessions_table() -> None:
    with engine.begin() as conn:
        conn.execute(text(DDL))


def create_session() -> tuple[str, str]:
    session_id = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + SESSION_TTL

    init_sessions_table()

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                insert into admin_sessions
                    (session_hash, csrf_hash, expires_at)
                values
                    (:session_hash, :csrf_hash, :expires_at)
                """
            ),
            {
                "session_hash": hash_value(session_id),
                "csrf_hash": hash_value(csrf_token),
                "expires_at": expires_at,
            },
        )

    return session_id, csrf_token


def validate_session(session_id: str) -> bool:
    init_sessions_table()

    with engine.connect() as conn:
        row = conn.execute(
            text(
                """
                select 1
                from admin_sessions
                where session_hash = :session_hash
                  and expires_at > now()
                """
            ),
            {"session_hash": hash_value(session_id)},
        ).first()

    return row is not None


def validate_csrf(session_id: str, csrf_token: str) -> bool:
    init_sessions_table()

    with engine.connect() as conn:
        row = conn.execute(
            text(
                """
                select csrf_hash
                from admin_sessions
                where session_hash = :session_hash
                  and expires_at > now()
                """
            ),
            {"session_hash": hash_value(session_id)},
        ).first()

    if row is None:
        return False

    return secrets.compare_digest(row[0], hash_value(csrf_token))


def revoke_session(session_id: str) -> None:
    init_sessions_table()

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                delete from admin_sessions
                where session_hash = :session_hash
                """
            ),
            {"session_hash": hash_value(session_id)},
        )
