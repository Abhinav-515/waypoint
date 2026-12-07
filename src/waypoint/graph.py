from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class State(TypedDict):
    request: str
    amount: float
    intent: str
    draft: str
    attempts: int


def classify(state: State) -> dict:
    intent = "refund" if "refund" in state["request"].lower() else "support"
    return {"intent": intent}


def route_intent(state: State) -> str:
    return "refund" if state["intent"] == "refund" else "support"


def draft_refund(state: State) -> dict:
    attempts = state.get("attempts", 0) + 1
    draft = f"Refund ${state['amount']:.2f} to customer."
    if attempts >= 2:
        draft += " Reason: item arrived damaged."
    return {"draft": draft, "attempts": attempts}


def route_quality(state: State) -> str:
    if "Reason:" in state["draft"] or state["attempts"] >= 3:
        return "done"
    return "retry"


def answer_support(state: State) -> dict:
    return {"draft": "Here is a general support answer."}


builder = StateGraph(State)
builder.add_node("classify", classify)
builder.add_node("draft_refund", draft_refund)
builder.add_node("answer_support", answer_support)

builder.add_edge(START, "classify")
builder.add_conditional_edges(
    "classify",
    route_intent,
    {"refund": "draft_refund", "support": "answer_support"},
)
builder.add_conditional_edges(
    "draft_refund",
    route_quality,
    {"retry": "draft_refund", "done": END},
)
builder.add_edge("answer_support", END)

graph = builder.compile()


if __name__ == "__main__":
    print("REFUND RUN:")
    print(graph.invoke({"request": "I want a refund", "amount": 49.99, "attempts": 0}))
    print()
    print("SUPPORT RUN:")
    print(graph.invoke({"request": "How do I reset my password?", "amount": 0.0, "attempts": 0}))
