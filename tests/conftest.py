import pytest

from waypoint import gemini_fallback


@pytest.fixture(autouse=True)
def reset_fallback_memory():
    gemini_fallback.reset()
    yield
    gemini_fallback.reset()


@pytest.fixture(autouse=True)
def no_real_retrieval(monkeypatch):
    from waypoint import graph

    monkeypatch.setattr(graph, "search_docs", lambda q, k=3: [])
