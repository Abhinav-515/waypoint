import sys
import uuid

from langgraph.types import Command

from waypoint.db import postgres_checkpointer
from waypoint.graph import build_graph
from waypoint.guardrails import GuardrailError, guard_input, redact_pii
from waypoint.runs import save_run
from waypoint.tracing import setup_tracing, span


def run(saver):
    request = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "My blender arrived cracked, I want a refund please."
    )
    order_id = sys.argv[2] if len(sys.argv) > 2 else "A1001"

    try:
        guarded = guard_input(request)
    except GuardrailError as exc:
        print("\nREQUEST BLOCKED:", exc)
        save_run(
            str(uuid.uuid4()), redact_pii(request)[0], order_id, "blocked", str(exc)
        )
        return
    request = guarded.text

    graph = build_graph(saver)
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    graph.invoke({"request": request, "order_id": order_id, "attempts": 0}, config)
    snapshot = graph.get_state(config)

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
    final = graph.invoke(Command(resume={"approved": answer == "y"}), config)
    status = "completed" if answer == "y" else "rejected"
    save_run(thread_id, request, order_id, status, final["result"])
    print("\nFINAL:", final["result"])


def main():
    setup_tracing()
    with span("cli.main"), postgres_checkpointer() as saver:
        run(saver)


if __name__ == "__main__":
    main()
