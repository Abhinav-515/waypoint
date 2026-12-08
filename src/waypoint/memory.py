from sqlalchemy import text

from waypoint.embeddings import embed_texts
from waypoint.runs import engine
from waypoint.vectors import init_vector_tables


def _vec(v):
    return "[" + ",".join(str(x) for x in v) + "]"


def chunk_text(content, size=500):
    """Split text into chunks of roughly `size` characters, breaking on paragraphs."""
    chunks, current = [], ""
    for para in [p.strip() for p in content.split("\n\n") if p.strip()]:
        if current and len(current) + len(para) > size:
            chunks.append(current)
            current = para
        else:
            current = (current + "\n\n" + para).strip()
    if current:
        chunks.append(current)
    return chunks


def add_document(source, content, size=500):
    init_vector_tables()
    chunks = chunk_text(content, size)
    vectors = embed_texts(chunks)
    sql = text("""insert into doc_chunks (source, chunk_index, content, embedding)
                  values (:s, :i, :c, cast(:e as vector))
                  on conflict (source, chunk_index) do update
                  set content = excluded.content, embedding = excluded.embedding""")
    with engine.begin() as conn:
        for i, (c, v) in enumerate(zip(chunks, vectors)):
            conn.execute(sql, {"s": source, "i": i, "c": c, "e": _vec(v)})
    return len(chunks)


def search_docs(question, k=3):
    q = _vec(embed_texts([question], task="RETRIEVAL_QUERY")[0])
    sql = text("""select source, content, 1 - (embedding <=> cast(:q as vector)) as score
                  from doc_chunks order by embedding <=> cast(:q as vector) limit :k""")
    with engine.connect() as conn:
        return [tuple(r) for r in conn.execute(sql, {"q": q, "k": k})]


def remember(entity_type, entity_id, fact):
    init_vector_tables()
    v = _vec(embed_texts([fact])[0])
    sql = text("""insert into entity_memory (entity_type, entity_id, fact, embedding)
                  values (:t, :i, :f, cast(:e as vector)) on conflict do nothing""")
    with engine.begin() as conn:
        conn.execute(sql, {"t": entity_type, "i": entity_id, "f": fact, "e": v})


def recall(question, entity_type, entity_id, k=3):
    q = _vec(embed_texts([question], task="RETRIEVAL_QUERY")[0])
    sql = text("""select fact, 1 - (embedding <=> cast(:q as vector)) as score
                  from entity_memory where entity_type = :t and entity_id = :i
                  order by embedding <=> cast(:q as vector) limit :k""")
    with engine.connect() as conn:
        return [
            tuple(r)
            for r in conn.execute(
                sql, {"q": q, "t": entity_type, "i": entity_id, "k": k}
            )
        ]
