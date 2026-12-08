import json

from sqlalchemy import text

from waypoint.embeddings import EMBED_DIM, embed_texts
from waypoint.runs import engine

THRESHOLD = 0.85
TTL_HOURS = 24

DDL = [
    f"""create table if not exists semantic_cache (
        id bigserial primary key,
        question text not null,
        embedding vector({EMBED_DIM}) not null,
        answer text not null,
        sources text not null,
        created_at timestamptz not null default now()
    )""",
    "create index if not exists semantic_cache_emb_idx on semantic_cache using hnsw (embedding vector_cosine_ops)",
]


def _vec(v):
    return "[" + ",".join(str(x) for x in v) + "]"


def init_cache_table():
    with engine.begin() as conn:
        for stmt in DDL:
            conn.execute(text(stmt))


def lookup(question, threshold=THRESHOLD, ttl_hours=TTL_HOURS):
    """Return {"answer", "sources", "score"} for a close, fresh cached question, else None."""
    init_cache_table()
    q = _vec(embed_texts([question], task="RETRIEVAL_QUERY")[0])
    sql = text("""select answer, sources, 1 - (embedding <=> cast(:q as vector)) as score
                  from semantic_cache
                  where created_at > now() - cast(:h as double precision) * interval '1 hour'
                  order by embedding <=> cast(:q as vector) limit 1""")
    with engine.connect() as conn:
        row = conn.execute(sql, {"q": q, "h": ttl_hours}).fetchone()
    if row is None or row[2] < threshold:
        return None
    return {"answer": row[0], "sources": json.loads(row[1]), "score": float(row[2])}


def store(question, answer, sources):
    init_cache_table()
    q = _vec(embed_texts([question], task="RETRIEVAL_QUERY")[0])
    sql = text("""insert into semantic_cache (question, embedding, answer, sources)
                  values (:question, cast(:q as vector), :answer, :sources)""")
    with engine.begin() as conn:
        conn.execute(
            sql,
            {
                "question": question,
                "q": q,
                "answer": answer,
                "sources": json.dumps(list(sources)),
            },
        )


def clear():
    init_cache_table()
    with engine.begin() as conn:
        conn.execute(text("delete from semantic_cache"))
