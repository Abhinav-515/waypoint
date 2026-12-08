import uuid

from sqlalchemy import text

from waypoint import memory
from waypoint.embeddings import EMBED_DIM
from waypoint.runs import engine


def unit(i):
    v = [0.0] * EMBED_DIM
    v[i] = 1.0
    return v


def test_chunk_text_merges_short_paragraphs():
    assert memory.chunk_text("aaa\n\nbbb", size=500) == ["aaa\n\nbbb"]


def test_chunk_text_splits_when_over_size():
    assert memory.chunk_text("aaaa\n\nbbbb", size=5) == ["aaaa", "bbbb"]


def test_chunk_text_ignores_blank_input():
    assert memory.chunk_text("  \n\n  ") == []


def test_search_and_recall_rank_with_fake_embeddings(monkeypatch):
    tag = "test-" + str(uuid.uuid4())
    lookup = {
        "alpha text": unit(0),
        "beta text": unit(1),
        "fact one": unit(2),
        "fact two": unit(3),
        "query alpha": unit(0),
        "query fact": unit(2),
    }
    monkeypatch.setattr(
        memory,
        "embed_texts",
        lambda texts, task="RETRIEVAL_DOCUMENT": [lookup[t] for t in texts],
    )
    try:
        memory.add_document(tag, "alpha text\n\nbeta text", size=5)
        top = memory.search_docs("query alpha", k=5)
        mine = [r for r in top if r[0] == tag]
        assert mine[0][1] == "alpha text"
        memory.remember("customer", tag, "fact one")
        memory.remember("customer", tag + "-other", "fact two")
        facts = memory.recall("query fact", "customer", tag)
        assert [f[0] for f in facts] == ["fact one"]
    finally:
        with engine.begin() as conn:
            conn.execute(text("delete from doc_chunks where source = :t"), {"t": tag})
            conn.execute(
                text("delete from entity_memory where entity_id in (:a, :b)"),
                {"a": tag, "b": tag + "-other"},
            )
