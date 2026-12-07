from sqlalchemy import text

from waypoint.embeddings import EMBED_DIM
from waypoint.runs import engine

DDL = [
    "create extension if not exists vector",
    f"""create table if not exists doc_chunks (
        id bigserial primary key,
        source text not null,
        chunk_index int not null,
        content text not null,
        embedding vector({EMBED_DIM}) not null,
        created_at timestamptz not null default now(),
        unique (source, chunk_index)
    )""",
    f"""create table if not exists entity_memory (
        id bigserial primary key,
        entity_type text not null,
        entity_id text not null,
        fact text not null,
        embedding vector({EMBED_DIM}) not null,
        created_at timestamptz not null default now(),
        unique (entity_type, entity_id, fact)
    )""",
    "create index if not exists doc_chunks_emb_idx on doc_chunks using hnsw (embedding vector_cosine_ops)",
    "create index if not exists entity_memory_emb_idx on entity_memory using hnsw (embedding vector_cosine_ops)",
]


def init_vector_tables():
    with engine.begin() as conn:
        for stmt in DDL:
            conn.execute(text(stmt))
