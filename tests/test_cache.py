import uuid

import pytest
from sqlalchemy import text

from waypoint import cache
from waypoint.embeddings import EMBED_DIM
from waypoint.runs import engine


def unit(i):
    v = [0.0] * EMBED_DIM
    v[i] = 1.0
    return v


def slanted():
    v = [0.0] * EMBED_DIM
    v[0], v[1] = 0.8, 0.6
    return v


@pytest.fixture
def tag():
    t = "cachetest-" + str(uuid.uuid4())
    yield t
    with engine.begin() as conn:
        conn.execute(
            text("delete from semantic_cache where question like :p"), {"p": t + "%"}
        )


def fake_embed(monkeypatch, mapping):
    monkeypatch.setattr(
        cache,
        "embed_texts",
        lambda texts, task="RETRIEVAL_DOCUMENT": [mapping[t] for t in texts],
    )


def test_stored_answer_is_found_again(monkeypatch, tag):
    fake_embed(monkeypatch, {tag + " a": unit(10), tag + " b": unit(10)})
    cache.store(tag + " a", "42 days", ["policy"])
    hit = cache.lookup(tag + " b")
    assert (
        hit["answer"] == "42 days"
        and hit["sources"] == ["policy"]
        and hit["score"] > 0.99
    )


def test_unrelated_question_misses(monkeypatch, tag):
    fake_embed(monkeypatch, {tag + " a": unit(10), tag + " other": unit(11)})
    cache.store(tag + " a", "42 days", ["policy"])
    assert cache.lookup(tag + " other") is None


def test_threshold_controls_hits(monkeypatch, tag):
    fake_embed(monkeypatch, {tag + " a": unit(0), tag + " close": slanted()})
    cache.store(tag + " a", "answer", [])
    assert cache.lookup(tag + " close") is None
    assert cache.lookup(tag + " close", threshold=0.75)["answer"] == "answer"


def test_expired_entries_are_ignored(monkeypatch, tag):
    fake_embed(monkeypatch, {tag + " a": unit(12), tag + " b": unit(12)})
    cache.store(tag + " a", "old answer", [])
    with engine.begin() as conn:
        conn.execute(
            text(
                "update semantic_cache set created_at = now() - interval '48 hours' where question = :q"
            ),
            {"q": tag + " a"},
        )
    assert cache.lookup(tag + " b") is None
    assert cache.lookup(tag + " b", ttl_hours=72)["answer"] == "old answer"
