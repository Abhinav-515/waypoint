from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from waypoint import graph as graph_module
from waypoint.graph import Intent, RefundDraft, build_graph, route_quality

GOOD = RefundDraft(message="Refund $49.99 issued.", reason="item damaged")
BAD = RefundDraft(message="Refund issued.", reason="")


def make_fake(intent, drafts):
    queue = list(drafts)

    def fake(prompt, model, schema=None, retries=3):
        if schema is Intent:
            return Intent(intent=intent)
        if schema is RefundDraft:
            return queue.pop(0)
        return "Here is a general support answer."

    return fake


def start(monkeypatch, intent, drafts, thread="t1"):
    monkeypatch.setattr(graph_module.llm, "call_llm", make_fake(intent, drafts))
    g = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": thread}}
    g.invoke({"request": "x", "amount": 49.99, "attempts": 0}, config)
    return g, config


def test_refund_pauses_before_issuing(monkeypatch):
    g, config = start(monkeypatch, "refund", [GOOD])
    snap = g.get_state(config)
    assert snap.next == ("human_approval",)
    assert "result" not in snap.values
    assert snap.tasks[0].interrupts[0].value["amount"] == 49.99


def test_approve_issues_refund(monkeypatch):
    g, config = start(monkeypatch, "refund", [GOOD])
    final = g.invoke(Command(resume={"approved": True}), config)
    assert "issued" in final["result"]
    assert g.get_state(config).next == ()


def test_reject_moves_no_money(monkeypatch):
    g, config = start(monkeypatch, "refund", [GOOD])
    final = g.invoke(Command(resume={"approved": False}), config)
    assert "rejected" in final["result"]


def test_retry_then_pause(monkeypatch):
    g, config = start(monkeypatch, "refund", [BAD, GOOD])
    snap = g.get_state(config)
    assert snap.values["attempts"] == 2
    assert snap.next == ("human_approval",)


def test_loop_stops_at_three_attempts(monkeypatch):
    g, config = start(monkeypatch, "refund", [BAD, BAD, BAD])
    assert g.get_state(config).values["attempts"] == 3


def test_support_never_pauses(monkeypatch):
    g, config = start(monkeypatch, "support", [])
    snap = g.get_state(config)
    assert snap.next == ()
    assert "support answer" in snap.values["draft"]


def test_route_quality_rules():
    ok = {"draft": "Refund $10.00", "reason": "late", "attempts": 1, "amount": 10.0}
    assert route_quality(ok) == "done"
    assert route_quality({**ok, "reason": ""}) == "retry"
    assert route_quality({"draft": "x", "reason": "", "attempts": 3, "amount": 10.0}) == "done"
