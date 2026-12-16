import sys
import uuid

from langgraph.types import Command

from waypoint.db import postgres_checkpointer
from waypoint.graph import build_graph
from waypoint.guardrails import (
    BudgetExceeded,
    GuardrailError,
    PromptInjectionDetected,
    guard_input,
)
from waypoint.runs import (
    append_audit_event,
    init_runs_table,
    persist_workflow_failure_best_effort,
    save_run,
)
from waypoint.tracing import setup_tracing, span


def run(saver):
    request = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "My blender arrived cracked, I want a refund please."
    )
    order_id = sys.argv[2] if len(sys.argv) > 2 else "A1001"
    thread_id = str(uuid.uuid4())
    audit_order_id = order_id.strip() if order_id else None
    append_audit_event(
        thread_id,
        "workflow:request-received",
        "workflow_request_received",
        order_id=audit_order_id,
        details={"source": "cli"},
    )

    try:
        guarded = guard_input(request)
    except GuardrailError as exc:
        print("\nREQUEST BLOCKED:", exc)
        if isinstance(exc, PromptInjectionDetected):
            reason_code = "prompt_injection_blocked"
        elif isinstance(exc, BudgetExceeded):
            reason_code = "input_budget_exceeded"
        else:
            reason_code = "request_validation_failed"
        append_audit_event(
            thread_id,
            "workflow:blocked",
            "workflow_blocked",
            order_id=audit_order_id,
            details={"source": "cli", "reason_code": reason_code},
        )
        save_run(
            thread_id,
            "Request omitted because input validation failed.",
            order_id,
            "blocked",
            "Request blocked by security checks.",
        )
        return
    request = guarded.text

    try:
        graph = build_graph(saver, audit_writer=append_audit_event)
    except Exception:
        persist_workflow_failure_best_effort(
            thread_id,
            request,
            order_id,
            "cli",
            save_summary=save_run,
            audit_writer=append_audit_event,
            audit_order_id=audit_order_id,
        )
        raise
    config = {"configurable": {"thread_id": thread_id, "audit_source": "cli"}}

    try:
        graph.invoke({"request": request, "order_id": order_id, "attempts": 0}, config)
        snapshot = graph.get_state(config)
    except Exception:
        persist_workflow_failure_best_effort(
            thread_id,
            request,
            order_id,
            "cli",
            save_summary=save_run,
            audit_writer=append_audit_event,
            audit_order_id=audit_order_id,
        )
        raise

    if not snapshot.next:
        output = snapshot.values.get("result") or snapshot.values.get("draft")
        save_run(thread_id, request, order_id, "completed", str(output))
        print("\nNo approval needed.")
        print("OUTPUT:", snapshot.values.get("result") or snapshot.values.get("draft"))
        return

    payload = snapshot.tasks[0].interrupts[0].value
    save_run(thread_id, request, order_id, "awaiting_approval")
    print("\nAPPROVAL NEEDED")
    print("  Order :", payload["order_id"])
    print("  Amount:", payload["amount"])
    print("  Draft :", payload["draft"])
    print("  Reason:", payload["reason"])

    answer = input("\nApprove refund? (y/n): ").strip().lower()
    try:
        final = graph.invoke(Command(resume={"approved": answer == "y"}), config)
    except Exception:
        persist_workflow_failure_best_effort(
            thread_id,
            request,
            order_id,
            "cli",
            save_summary=save_run,
            audit_writer=append_audit_event,
            audit_order_id=audit_order_id,
        )
        raise
    status = "completed" if answer == "y" else "rejected"
    save_run(thread_id, request, order_id, status, final["result"])
    print("\nFINAL:", final["result"])


def main():
    setup_tracing()
    init_runs_table()
    with span("cli.main"), postgres_checkpointer() as saver:
        run(saver)


if __name__ == "__main__":
    main()
