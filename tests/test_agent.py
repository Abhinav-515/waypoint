import pytest

from waypoint import agent, sql_agent


def test_route_question_sql(monkeypatch):
    monkeypatch.setattr(agent, "_call", lambda prompt, schema=None: agent.Route(route="sql"))
    assert agent.route_question("how many orders?") == "sql"


def test_route_question_unknown_defaults_to_docs(monkeypatch):
    monkeypatch.setattr(agent, "_call", lambda prompt, schema=None: agent.Route(route="weird"))
    assert agent.route_question("anything") == "docs"


def test_ask_uses_sql_path(monkeypatch):
    monkeypatch.setattr(agent, "route_question", lambda q: "sql")
    monkeypatch.setattr(agent, "answer_question", lambda q: {"ok": True, "rows": [(2,)], "sql": "select 2"})
    r = agent.ask("how many shipped?")
    assert r == {"route": "sql", "ok": True, "answer": [(2,)], "detail": "select 2"}


def test_ask_uses_docs_path(monkeypatch):
    monkeypatch.setattr(agent, "route_question", lambda q: "docs")
    monkeypatch.setattr(agent, "search_docs", lambda q, k=3: [("policy", "Express takes 1 to 2 days.", 0.9)])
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
            raise Exception("429 RESOURCE_EXHAUSTED")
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
            raise Exception("429 RESOURCE_EXHAUSTED")
        return sql_agent.SQLQuery(sql="select 1")

    monkeypatch.setattr(sql_agent, "call_llm", fake)
    assert sql_agent._ask("prompt").sql == "select 1"
    assert used == [sql_agent.MODEL_SMART, sql_agent.MODEL_FAST]
