import sys
import uuid

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from waypoint.graph import build_graph


def main():
    request = sys.argv[1] if len(sys.argv) > 1 else "My blender arrived cracked, I want a refund please."
    order_id = sys.argv[2] if len(sys.argv) > 2 else "A1001"

    graph = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}

    graph.invoke({"request": request, "order_id": order_id, "attempts": 0}, config)
    snapshot = graph.get_state(config)

    if not snapshot.next:
        print("\nNo approval needed.")
        print("OUTPUT:", snapshot.values.get("result") or snapshot.values.get("draft"))
        return

    payload = snapshot.tasks[0].interrupts[0].value
    print("\nAPPROVAL NEEDED")
    print("  Order :", payload["order_id"])
    print("  Amount:", payload["amount"])
    print("  Draft :", payload["draft"])
    print("  Reason:", payload["reason"])

    answer = input("\nApprove refund? (y/n): ").strip().lower()
    final = graph.invoke(Command(resume={"approved": answer == "y"}), config)
    print("\nFINAL:", final["result"])


if __name__ == "__main__":
    main()
