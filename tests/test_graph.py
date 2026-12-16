import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from waypoint import graph as graph_module
from waypoint.graph import Intent, RefundDraft, build_graph, route_quality

GOOD = RefundDraft(
    message="Refund $49.99 issued.",
    reason="blender arrived damaged",
)
BAD = RefundDraft(message="Refund issued.", reason="")

ORDER = {
    "order_id": "A1001",
    "customer_id": "C001",
    "item": "Blender",
    "amount": 49.99,
    "status": "delivered",
}


class AuditRecorder:
    def __init__(self, fail_on_event=None):
        self.events = []
        self.fail_on_event = fail_on_event
        self.failed_events = []

    def __call__(self, thread_id, event_key, event_type, order_id=None, details=None):
        if event_type == self.fail_on_event:
            self.failed_events.append(
                {
                    "thread_id": thread_id,
                    "event_key": event_key,
                    "event_type": event_type,
                    "order_id": order_id,
                    "details": details,
                }
            )
            raise RuntimeError("audit store unavailable")
        if any(
            event["thread_id"] == thread_id and event["event_key"] == event_key
            for event in self.events
        ):
            return False
        self.events.append(
            {
                "thread_id": thread_id,
                "event_key": event_key,
                "event_type": event_type,
                "order_id": order_id,
                "details": details,
            }
        )
        return True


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


def start(monkeypatch, intent, drafts, mcp_response=None, extra=None, audit_store=None):
    audit_store = audit_store or AuditRecorder()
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
    g = build_graph(InMemorySaver(), audit_writer=audit_store)
    config = {"configurable": {"thread_id": "t1", "audit_source": "api"}}
    state = {
        "request": "The blender arrived damaged.",
        "order_id": "A1001",
        "attempts": 0,
    }
    state.update(extra or {})
    audit_store(
        "t1",
        "workflow:request-received",
        "workflow_request_received",
        order_id=state.get("order_id"),
        details={"source": "api"},
    )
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


def test_audit_records_successful_refund_lifecycle_in_order(monkeypatch):
    audit = AuditRecorder()
    g, config = start(monkeypatch, "refund", [GOOD], audit_store=audit)

    assert g.get_state(config).next == ("human_approval",)
    g.invoke(Command(resume={"approved": True}), config)

    events = audit.events
    assert [event["event_type"] for event in events] == [
        "workflow_request_received",
        "workflow_intent_classified",
        "order_lookup_started",
        "order_lookup_completed",
        "source_amount_validation",
        "draft_attempt_started",
        "draft_validation",
        "approval_requested",
        "approval_decision",
        "refund_simulation_started",
        "workflow_outcome",
    ]
    assert all(event["thread_id"] == "t1" for event in events)
    assert all(event["order_id"] == "A1001" for event in events)
    assert events[-1]["details"]["outcome"] == "simulated_refund_completed"
    assert "The blender arrived damaged." not in repr(events)
    assert GOOD.message not in repr(events)
    assert GOOD.reason not in repr(events)


def test_audit_records_rejection_without_simulated_refund(monkeypatch):
    audit = AuditRecorder()
    g, config = start(monkeypatch, "refund", [GOOD], audit_store=audit)
    g.invoke(Command(resume={"approved": False}), config)

    assert audit.events[-1]["event_type"] == "workflow_outcome"
    assert audit.events[-1]["details"] == {
        "source": "api",
        "outcome": "rejected",
        "reason_code": "reviewer_rejected",
    }
    assert not any(
        event["event_type"] == "refund_simulation_started" for event in audit.events
    )
    assert (
        sum(event["event_type"] == "approval_requested" for event in audit.events) == 1
    )


def test_audit_records_blocked_invalid_source_amount(monkeypatch):
    audit = AuditRecorder()
    g, config = start(
        monkeypatch,
        "refund",
        [],
        mcp_response={"found": True, "order": {**ORDER, "amount": "49.991"}},
        audit_store=audit,
    )
    snapshot = g.get_state(config)

    assert snapshot.values["blocked"] is True
    assert [event["event_type"] for event in audit.events[-3:]] == [
        "order_lookup_completed",
        "source_amount_validation",
        "workflow_blocked",
    ]
    assert audit.events[-1]["details"]["reason_code"] == "invalid_source_amount"
    assert not any(
        event["event_type"] == "draft_attempt_started" for event in audit.events
    )


def test_audit_failure_prevents_refund_simulation(monkeypatch):
    audit = AuditRecorder(fail_on_event="approval_decision")
    issue_calls = []
    monkeypatch.setattr(
        graph_module,
        "issue_refund",
        lambda state: issue_calls.append(state) or {"result": "issued"},
    )
    g, config = start(monkeypatch, "refund", [GOOD], audit_store=audit)

    with pytest.raises(RuntimeError, match="audit store unavailable"):
        g.invoke(Command(resume={"approved": True}), config)
    assert issue_calls == []


def test_refund_simulation_audit_failure_prevents_issuing(monkeypatch):
    audit = AuditRecorder(fail_on_event="refund_simulation_started")
    issue_calls = []
    monkeypatch.setattr(
        graph_module,
        "issue_refund",
        lambda state: issue_calls.append(state) or {"result": "issued"},
    )
    g, config = start(monkeypatch, "refund", [GOOD], audit_store=audit)

    with pytest.raises(RuntimeError, match="audit store unavailable"):
        g.invoke(Command(resume={"approved": True}), config)

    assert issue_calls == []


def test_audit_records_failed_draft_generation_without_exception_text(monkeypatch):
    audit = AuditRecorder()

    def fail_draft(prompt, schema=None):
        raise RuntimeError("private customer text must not be logged")

    monkeypatch.setattr(graph_module.agent, "_call", fail_draft)
    with pytest.raises(RuntimeError, match="private customer text"):
        start(
            monkeypatch,
            "refund",
            [],
            audit_store=audit,
        )

    failure = audit.events[-1]
    assert failure["event_type"] == "workflow_failed"
    assert failure["details"]["reason_code"] == "draft_generation_failed"
    assert "private customer text" not in repr(audit.events)


def test_draft_exception_is_preserved_when_failure_audit_fails(monkeypatch, caplog):
    audit = AuditRecorder(fail_on_event="workflow_failed")
    original_error = RuntimeError("private draft generation error")

    def fail_draft(prompt, schema=None):
        raise original_error

    monkeypatch.setattr(graph_module.agent, "_call", fail_draft)

    with pytest.raises(RuntimeError) as raised:
        start(monkeypatch, "refund", [], audit_store=audit)

    assert raised.value is original_error
    assert audit.failed_events[0]["details"] == {
        "source": "api",
        "reason_code": "draft_generation_failed",
    }
    assert "private draft generation error" not in caplog.text


def test_order_lookup_exception_is_preserved_when_failure_audit_fails(
    monkeypatch, caplog
):
    audit = AuditRecorder(fail_on_event="workflow_failed")
    original_error = RuntimeError("private lookup error")
    fake_llm = make_fake_llm("refund", [])
    monkeypatch.setattr(graph_module.llm, "call_llm", fake_llm)
    monkeypatch.setattr(graph_module.agent, "call_llm", fake_llm)

    def fail_lookup(name, arguments):
        raise original_error

    monkeypatch.setattr(graph_module.mcp_client, "call_tool", fail_lookup)
    graph = build_graph(InMemorySaver(), audit_writer=audit)
    config = {"configurable": {"thread_id": "lookup-test", "audit_source": "api"}}
    request_state = {
        "request": "The blender arrived damaged.",
        "order_id": "A1001",
        "attempts": 0,
    }

    with pytest.raises(RuntimeError) as raised:
        graph.invoke(request_state, config)

    assert raised.value is original_error
    assert audit.failed_events[0]["details"] == {
        "source": "api",
        "reason_code": "lookup_failed",
    }
    assert "private lookup error" not in caplog.text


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
    audit = AuditRecorder()

    def track_issue_refund(state):
        issue_calls.append(state)
        return {"result": "Refund issued (simulated)."}

    monkeypatch.setattr(graph_module, "issue_refund", track_issue_refund)
    g, config = start(monkeypatch, "refund", [BAD, BAD, BAD], audit_store=audit)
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
    draft_events = [
        event for event in audit.events if event["event_type"] == "draft_validation"
    ]
    assert [event["details"]["attempt"] for event in draft_events] == [1, 2, 3]
    assert audit.events[-1]["details"]["reason_code"] == "attempts_exhausted"


def test_audit_records_missing_order_id_as_blocked(monkeypatch):
    audit = AuditRecorder()
    g, config = start(
        monkeypatch,
        "refund",
        [],
        extra={"order_id": ""},
        audit_store=audit,
    )

    snapshot = g.get_state(config)

    assert snapshot.values["blocked"] is True
    assert audit.events[-1]["event_type"] == "workflow_blocked"
    assert audit.events[-1]["details"]["reason_code"] == "missing_order_id"


def test_unknown_order_stops_early(monkeypatch):
    audit = AuditRecorder()
    g, config = start(
        monkeypatch, "refund", [], mcp_response={"found": False}, audit_store=audit
    )
    snap = g.get_state(config)
    assert snap.next == ()
    assert "not found" in snap.values["result"]
    assert snap.values["attempts"] == 0
    assert audit.events[-1]["details"]["reason_code"] == "order_not_found"
    assert audit.events[-1]["order_id"] == "A1001"


def test_already_refunded_order_stops(monkeypatch):
    refunded = {**ORDER, "status": "refunded"}
    audit = AuditRecorder()
    g, config = start(
        monkeypatch,
        "refund",
        [],
        mcp_response={"found": True, "order": refunded},
        audit_store=audit,
    )
    snap = g.get_state(config)
    assert snap.next == ()
    assert "already refunded" in snap.values["result"]
    assert audit.events[-1]["details"]["reason_code"] == "already_refunded"


@pytest.mark.parametrize(
    "amount",
    [None, "not-a-number", "NaN", "Infinity", 0, -1, "0.001", 49.991],
)
def test_invalid_source_amount_blocks_before_draft_generation(monkeypatch, amount):
    draft_calls = []

    def track_draft_refund(state):
        draft_calls.append(state)
        return {
            "draft": "Refund $49.99 issued.",
            "reason": "blender damaged",
            "attempts": 1,
        }

    monkeypatch.setattr(graph_module, "draft_refund", track_draft_refund)
    g, config = start(
        monkeypatch,
        "refund",
        [],
        mcp_response={"found": True, "order": {**ORDER, "amount": amount}},
    )
    snap = g.get_state(config)
    assert snap.next == ()
    assert snap.values["blocked"] is True
    assert "invalid refund amount" in snap.values["result"]
    assert snap.values.get("attempts", 0) == 0
    assert draft_calls == []


def test_support_never_calls_mcp(monkeypatch):
    monkeypatch.setattr(graph_module.llm, "call_llm", make_fake_llm("support", []))

    def boom(name, arguments):
        raise AssertionError("MCP must not be called on the support path")

    monkeypatch.setattr(graph_module.mcp_client, "call_tool", boom)
    g = build_graph(InMemorySaver(), audit_writer=AuditRecorder())
    config = {"configurable": {"thread_id": "t2", "audit_source": "api"}}
    g.invoke({"request": "reset password", "order_id": "", "attempts": 0}, config)
    snap = g.get_state(config)
    assert snap.next == ()
    assert "support answer" in snap.values["draft"]


def test_end_to_end_with_real_mcp_server(monkeypatch):
    fake_llm = make_fake_llm("refund", [GOOD])
    monkeypatch.setattr(graph_module.llm, "call_llm", fake_llm)
    monkeypatch.setattr(graph_module.agent, "call_llm", fake_llm)

    g = build_graph(InMemorySaver(), audit_writer=AuditRecorder())
    config = {"configurable": {"thread_id": "t3", "audit_source": "api"}}

    g.invoke(
        {
            "request": "The blender arrived damaged; please refund.",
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
    ok = {
        "draft": "Refund $10.00",
        "reason": "blender damaged",
        "request": "The blender arrived damaged.",
        "attempts": 1,
        "amount": 10.0,
    }
    assert route_quality(ok) == "done"
    assert route_quality({**ok, "reason": ""}) == "retry"
    assert (
        route_quality(
            {
                "draft": "x",
                "reason": "",
                "request": "The blender arrived damaged.",
                "attempts": 3,
                "amount": 10.0,
            }
        )
        == "failed"
    )


@pytest.mark.parametrize(
    "message",
    [
        "Refund $49.9 issued.",
        "Refund $49.99.00 issued.",
        "Refund $39.99 issued.",
        "Refund $149.99 issued.",
        "Refund -$49.99 issued.",
        "Refund $0.00 issued.",
        "Refund $49.99 or $39.99.",
        "Refund $49.99 or 49.99 USD.",
        "Refund $49.99 or 39.99.",
    ],
)
def test_route_quality_rejects_invalid_or_ambiguous_amounts(message):
    state = {
        "draft": message,
        "reason": "blender arrived damaged",
        "request": "The blender arrived damaged.",
        "attempts": 1,
        "amount": 49.99,
    }
    assert route_quality(state) == "retry"


@pytest.mark.parametrize(
    "message",
    [
        "Refund $49.99 issued.",
        "Refund 49.99 USD issued.",
        "Refund 49.99 USD.",
    ],
)
def test_route_quality_accepts_supported_currency_formats(message):
    state = {
        "draft": message,
        "reason": "blender arrived damaged",
        "request": "The blender arrived damaged.",
        "attempts": 1,
        "amount": 49.99,
    }
    assert route_quality(state) == "done"


@pytest.mark.parametrize(
    ("amount", "message"),
    [
        (1234.99, "Refund $1,234.99 issued."),
        (1234.99, "Refund 1,234.99 USD issued."),
    ],
)
def test_route_quality_accepts_correctly_grouped_amounts(amount, message):
    state = {
        "draft": message,
        "reason": "blender arrived damaged",
        "request": "The blender arrived damaged.",
        "attempts": 1,
        "amount": amount,
    }
    assert route_quality(state) == "done"


@pytest.mark.parametrize(
    ("amount", "message"),
    [
        (12.99, "Refund $1,2.99 issued."),
        (123456.99, "Refund $1,23,456.99 issued."),
    ],
)
def test_route_quality_rejects_incorrectly_grouped_amounts(amount, message):
    state = {
        "draft": message,
        "reason": "blender arrived damaged",
        "request": "The blender arrived damaged.",
        "attempts": 1,
        "amount": amount,
    }
    assert route_quality(state) == "retry"


@pytest.mark.parametrize(
    "reason",
    ["", "   ", "I want a refund", "blender", "the package arrived late"],
)
def test_route_quality_rejects_missing_generic_or_unrelated_reasons(reason):
    state = {
        "draft": "Refund $49.99 issued.",
        "reason": reason,
        "request": "The blender arrived damaged.",
        "order": ORDER,
        "attempts": 1,
        "amount": 49.99,
    }
    assert route_quality(state) == "retry"


@pytest.mark.parametrize("order_id", ["", "   ", None])
def test_refund_without_order_id_is_blocked_before_mcp(monkeypatch, order_id):
    monkeypatch.setattr(graph_module.llm, "call_llm", make_fake_llm("refund", []))
    calls = []

    def track_mcp(name, arguments):
        calls.append((name, arguments))
        raise AssertionError("MCP must not be called without an order ID")

    monkeypatch.setattr(graph_module.mcp_client, "call_tool", track_mcp)
    g = build_graph(InMemorySaver(), audit_writer=AuditRecorder())
    config = {"configurable": {"thread_id": "missing-order", "audit_source": "api"}}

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
