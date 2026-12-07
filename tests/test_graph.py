from waypoint import graph as graph_module
from waypoint.graph import Intent, RefundDraft, graph, route_quality


def make_fake(intent, drafts):
    queue = list(drafts)

    def fake(prompt, model, schema=None, retries=3):
        if schema is Intent:
            return Intent(intent=intent)
        if schema is RefundDraft:
            return queue.pop(0)
        return "Here is a general support answer."

    return fake


def test_refund_path_retries_until_valid(monkeypatch):
    bad = RefundDraft(message="Refund issued.", reason="")
    good = RefundDraft(message="Refund $49.99 issued.", reason="item damaged")
    monkeypatch.setattr(graph_module.llm, "call_llm", make_fake("refund", [bad, good]))
    result = graph.invoke({"request": "refund please", "amount": 49.99, "attempts": 0})
    assert result["intent"] == "refund"
    assert result["attempts"] == 2
    assert "49.99" in result["draft"]


def test_support_path(monkeypatch):
    monkeypatch.setattr(graph_module.llm, "call_llm", make_fake("support", []))
    result = graph.invoke({"request": "reset password", "amount": 0.0, "attempts": 0})
    assert result["intent"] == "support"
    assert result["attempts"] == 0
    assert "support answer" in result["draft"]


def test_loop_stops_at_three_attempts(monkeypatch):
    bad = RefundDraft(message="Refund issued.", reason="")
    monkeypatch.setattr(graph_module.llm, "call_llm", make_fake("refund", [bad, bad, bad]))
    result = graph.invoke({"request": "refund please", "amount": 49.99, "attempts": 0})
    assert result["attempts"] == 3


def test_route_quality_rules():
    assert route_quality({"draft": "Refund $10.00", "reason": "late", "attempts": 1, "amount": 10.0}) == "done"
    assert route_quality({"draft": "Refund $10.00", "reason": "", "attempts": 1, "amount": 10.0}) == "retry"
    assert route_quality({"draft": "x", "reason": "", "attempts": 3, "amount": 10.0}) == "done"
