import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from waypoint import graph as graph_module
from waypoint.graph import Intent, RefundDraft, build_graph, route_quality

GOOD = RefundDraft(message="Refund $49.99 issued.", reason="item damaged")
BAD = RefundDraft(message="Refund issued.", reason="")

ORDER = {
    "order_id": "A1001",
    "customer_id": "C001",
    "item": "Blender",
    "amount": 49.99,
    "status": "delivered",
}


def make_fake_llm(intent, drafts):
    queue = list(drafts)

    def fake(prompt, model, schema=None, retries=3):
        if schema is Intent:
            return Intent(intent=intent)
        if schema is RefundDraft:
            return queue.pop(0)
        return "Here is a general support answer."

    return fake


def fake_mcp(response):
    def fake(name, arguments):
        return response

    return fake


def start(monkeypatch, intent, drafts, mcp_response=None, extra=None):
    fake_llm = make_fake_llm(intent, drafts)
    monkeypatch.setattr(graph_module.llm, "call_llm", fake_llm)
    monkeypatch.setattr(graph_module.agent, "call_llm", fake_llm)
    monkeypatch.setattr(
        graph_module.mcp_client,
        "call_tool",
        fake_mcp(
            mcp_response
            if mcp_response is not None
            else {"found": True, "order": ORDER}
        ),
    )
    g = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": "t1"}}
    state = {"request": "x", "order_id": "A1001", "attempts": 0}
    state.update(extra or {})
    g.invoke(state, config)
    return g, config


def test_refund_pauses_before_issuing(monkeypatch):
    g, config = start(monkeypatch, "refund", [GOOD])
    snap = g.get_state(config)
    assert snap.next == ("human_approval",)
    assert "result" not in snap.values
    assert snap.tasks[0].interrupts[0].value["amount"] == 49.99


def test_amount_comes_from_tool_not_user(monkeypatch):
    g, config = start(monkeypatch, "refund", [GOOD], extra={"amount": 9999.0})
    assert g.get_state(config).values["amount"] == 49.99


def test_approve_issues_refund(monkeypatch):
    g, config = start(monkeypatch, "refund", [GOOD])
    final = g.invoke(Command(resume={"approved": True}), config)
    assert "issued" in final["result"]
    assert g.get_state(config).next == ()


def test_reject_moves_no_money(monkeypatch):
    g, config = start(monkeypatch, "refund", [GOOD])
    final = g.invoke(Command(resume={"approved": False}), config)
    assert "rejected" in final["result"]


@pytest.mark.parametrize("valid_attempt", [1, 2, 3])
def test_valid_draft_proceeds_to_approval_on_each_attempt(monkeypatch, valid_attempt):
    drafts = [BAD] * (valid_attempt - 1) + [GOOD]
    g, config = start(monkeypatch, "refund", drafts)
    snap = g.get_state(config)
    assert snap.values["attempts"] == valid_attempt
    assert snap.next == ("human_approval",)


def test_three_invalid_drafts_block_without_approval_or_refund(monkeypatch):
    issue_calls = []

    def track_issue_refund(state):
        issue_calls.append(state)
        return {"result": "Refund issued (simulated)."}

    monkeypatch.setattr(graph_module, "issue_refund", track_issue_refund)
    g, config = start(monkeypatch, "refund", [BAD, BAD, BAD])
    snap = g.get_state(config)
    assert snap.values["attempts"] == 3
    assert snap.next == ()
    assert snap.values["blocked"] is True
    assert snap.values["result"] == (
        "Refund draft validation failed after three attempts. "
        "No approval was requested and no refund was issued."
    )
    assert not snap.tasks
    assert issue_calls == []


def test_unknown_order_stops_early(monkeypatch):
    g, config = start(monkeypatch, "refund", [], mcp_response={"found": False})
    snap = g.get_state(config)
    assert snap.next == ()
    assert "not found" in snap.values["result"]
    assert snap.values["attempts"] == 0


def test_already_refunded_order_stops(monkeypatch):
    refunded = {**ORDER, "status": "refunded"}
    g, config = start(
        monkeypatch, "refund", [], mcp_response={"found": True, "order": refunded}
    )
    snap = g.get_state(config)
    assert snap.next == ()
    assert "already refunded" in snap.values["result"]


def test_support_never_calls_mcp(monkeypatch):
    monkeypatch.setattr(graph_module.llm, "call_llm", make_fake_llm("support", []))

    def boom(name, arguments):
        raise AssertionError("MCP must not be called on the support path")

    monkeypatch.setattr(graph_module.mcp_client, "call_tool", boom)
    g = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": "t2"}}
    g.invoke({"request": "reset password", "order_id": "", "attempts": 0}, config)
    snap = g.get_state(config)
    assert snap.next == ()
    assert "support answer" in snap.values["draft"]


def test_end_to_end_with_real_mcp_server(monkeypatch):
    fake_llm = make_fake_llm("refund", [GOOD])
    monkeypatch.setattr(graph_module.llm, "call_llm", fake_llm)
    monkeypatch.setattr(graph_module.agent, "call_llm", fake_llm)

    g = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": "t3"}}

    g.invoke(
        {
            "request": "refund please",
            "order_id": "A1001",
            "attempts": 0,
        },
        config,
    )

    snap = g.get_state(config)

    assert snap.next == ("human_approval",)
    assert snap.values["amount"] == 49.99
    assert snap.values["order"]["item"] == "Blender"


def test_route_quality_rules():
    ok = {"draft": "Refund $10.00", "reason": "late", "attempts": 1, "amount": 10.0}
    assert route_quality(ok) == "done"
    assert route_quality({**ok, "reason": ""}) == "retry"
    assert (
        route_quality({"draft": "x", "reason": "", "attempts": 3, "amount": 10.0})
        == "failed"
    )


@pytest.mark.parametrize("order_id", ["", "   ", None])
def test_refund_without_order_id_is_blocked_before_mcp(monkeypatch, order_id):
    monkeypatch.setattr(graph_module.llm, "call_llm", make_fake_llm("refund", []))
    calls = []

    def track_mcp(name, arguments):
        calls.append((name, arguments))
        raise AssertionError("MCP must not be called without an order ID")

    monkeypatch.setattr(graph_module.mcp_client, "call_tool", track_mcp)
    g = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": "missing-order"}}

    g.invoke(
        {"request": "please refund my purchase", "order_id": order_id, "attempts": 0},
        config,
    )

    snap = g.get_state(config)
    assert snap.next == ()
    assert snap.values["blocked"] is True
    assert "requires a valid order ID" in snap.values["result"]
    assert calls == []


def test_support_prompt_includes_retrieved_context(monkeypatch):
    seen = {}
    hit = ("doc.md", "Invalid body returns 422.", 0.7)
    monkeypatch.setattr(graph_module, "search_docs", lambda q, k=3: [hit])

    def fake(prompt, model, schema=None, retries=3):
        seen["prompt"] = prompt
        return "422"

    monkeypatch.setattr(graph_module.llm, "call_llm", fake)
    out = graph_module.answer_support({"request": "Status for invalid body?"})
    assert out == {"draft": "422"}
    assert "Invalid body returns 422." in seen["prompt"]


def test_support_still_answers_when_retrieval_fails(monkeypatch):
    def broken(q, k=3):
        raise RuntimeError("database down")

    monkeypatch.setattr(graph_module, "search_docs", broken)
    monkeypatch.setattr(graph_module.llm, "call_llm", lambda prompt, model, **kw: "ok")
    assert graph_module.answer_support({"request": "Hi"}) == {"draft": "ok"}
