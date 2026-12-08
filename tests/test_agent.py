import pytest

from waypoint import agent, sql_agent


def test_route_question_sql(monkeypatch):
    monkeypatch.setattr(
        agent, "_call", lambda prompt, schema=None: agent.Route(route="sql")
    )
    assert agent.route_question("how many orders?") == "sql"


def test_route_question_unknown_defaults_to_docs(monkeypatch):
    monkeypatch.setattr(
        agent, "_call", lambda prompt, schema=None: agent.Route(route="weird")
    )
    assert agent.route_question("anything") == "docs"


def test_ask_uses_sql_path(monkeypatch):
    monkeypatch.setattr(agent, "route_question", lambda q: "sql")
    monkeypatch.setattr(
        agent,
        "answer_question",
        lambda q: {"ok": True, "rows": [(2,)], "sql": "select 2"},
    )
    r = agent.ask("how many shipped?")
    assert r == {"route": "sql", "ok": True, "answer": [(2,)], "detail": "select 2"}


def test_ask_uses_docs_path(monkeypatch):
    monkeypatch.setattr(agent, "route_question", lambda q: "docs")
    monkeypatch.setattr(
        agent,
        "search_docs",
        lambda q, k=3: [("policy", "Express takes 1 to 2 days.", 0.9)],
    )
    monkeypatch.setattr(agent, "_call", lambda prompt, schema=None: "1 to 2 days")
    r = agent.ask("express shipping?")
    assert r["route"] == "docs" and r["ok"] is True
    assert r["answer"] == "1 to 2 days" and r["detail"] == ["policy"]


def test_ask_docs_with_no_hits(monkeypatch):
    monkeypatch.setattr(agent, "route_question", lambda q: "docs")
    monkeypatch.setattr(agent, "search_docs", lambda q, k=3: [])
    r = agent.ask("anything")
    assert r["ok"] is False


def test_call_falls_back_to_fast_model_on_429(monkeypatch):
    used = []

    def fake(prompt, model, schema=None):
        used.append(model)
        if model == agent.MODEL_SMART:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return "fast-answer"

    monkeypatch.setattr(agent, "call_llm", fake)
    assert agent._call("hi") == "fast-answer"
    assert used == [agent.MODEL_SMART, agent.MODEL_FAST]


def test_call_raises_unexpected_errors(monkeypatch):
    def boom(prompt, model, schema=None):
        raise ValueError("boom")

    monkeypatch.setattr(agent, "call_llm", boom)
    with pytest.raises(ValueError):
        agent._call("hi")


def test_sql_agent_ask_falls_back_on_429(monkeypatch):
    used = []

    def fake(prompt, model, schema=None):
        used.append(model)
        if model == sql_agent.MODEL_SMART:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return sql_agent.SQLQuery(sql="select 1")

    monkeypatch.setattr(sql_agent, "call_llm", fake)
    assert sql_agent._ask("prompt").sql == "select 1"
    assert used == [sql_agent.MODEL_SMART, sql_agent.MODEL_FAST]


def test_ask_returns_cached_document_answer(monkeypatch):
    monkeypatch.setattr(
        agent.cache,
        "lookup",
        lambda q: {
            "answer": "Cached answer",
            "sources": ["policy"],
            "score": 0.96,
        },
    )
    monkeypatch.setattr(
        agent,
        "route_question",
        lambda q: pytest.fail("Routing should be bypassed on cache hit"),
    )

    result = agent.ask("What is the shipping policy?")

    assert result["ok"] is True
    assert result["answer"] == "Cached answer"
    assert result["detail"] == ["policy"]
    assert result["cached"] is True


def test_ask_stores_successful_document_answer(monkeypatch):
    stored = []

    monkeypatch.setattr(agent.cache, "lookup", lambda q: None)
    monkeypatch.setattr(agent, "route_question", lambda q: "docs")
    monkeypatch.setattr(
        agent,
        "search_docs",
        lambda q, k=3: [("policy", "Express takes 2 days.", 0.9)],
    )
    monkeypatch.setattr(agent, "_call", lambda prompt, schema=None: "2 days")
    monkeypatch.setattr(
        agent.cache,
        "store",
        lambda q, answer, sources: stored.append((q, answer, sources)),
    )

    result = agent.ask("How long does express shipping take?")

    assert result["ok"] is True
    assert result["answer"] == "2 days"
    assert len(stored) == 1
    assert stored[0][1] == "2 days"
    assert stored[0][2] == ["policy"]


def test_ask_continues_when_cache_fails(monkeypatch):
    def cache_failure(question):
        raise RuntimeError("Cache database unavailable")

    monkeypatch.setattr(agent.cache, "lookup", cache_failure)
    monkeypatch.setattr(agent.cache, "store", cache_failure)
    monkeypatch.setattr(agent, "route_question", lambda q: "docs")
    monkeypatch.setattr(
        agent,
        "search_docs",
        lambda q, k=3: [("policy", "Express takes 2 days.", 0.9)],
    )
    monkeypatch.setattr(agent, "_call", lambda prompt, schema=None: "2 days")

    result = agent.ask("How long does express shipping take?")

    assert result["ok"] is True
    assert result["answer"] == "2 days"


def test_ask_does_not_cache_sql_results(monkeypatch):
    stored = []

    monkeypatch.setattr(agent.cache, "lookup", lambda q: None)
    monkeypatch.setattr(agent, "route_question", lambda q: "sql")
    monkeypatch.setattr(
        agent,
        "answer_question",
        lambda q: {"ok": True, "rows": [(5,)], "sql": "select 5"},
    )
    monkeypatch.setattr(
        agent.cache,
        "store",
        lambda *args: stored.append(args),
    )

    result = agent.ask("How many orders are there?")

    assert result["route"] == "sql"
    assert result["answer"] == [(5,)]
    assert stored == []
