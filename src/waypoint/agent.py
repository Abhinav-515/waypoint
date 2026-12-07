import time

from pydantic import BaseModel

from waypoint.config import MODEL_FAST, MODEL_SMART
from waypoint.gemini_fallback import mark_smart_exhausted, smart_available
from waypoint.llm import call_llm
from waypoint.memory import search_docs
from waypoint.sql_agent import answer_question


class Route(BaseModel):
    route: str


ROUTE_PROMPT = """Decide how to answer a question for a customer-support analytics assistant.
- Reply "sql" if it asks for numbers, counts, totals, lists or rankings about customers or orders.
- Reply "docs" if it asks about company policies, shipping, refunds, plans or how things work.
Question: {question}"""

DOCS_PROMPT = """Answer the question using only the context below.
If the context does not contain the answer, say you could not find it.
Context:
{context}

Question: {question}"""


def _call(prompt, schema=None):
    """Call Gemini, retrying on 503 and falling back to the fast model."""
    last = None
    models = (MODEL_SMART, MODEL_FAST) if smart_available() else (MODEL_FAST,)
    for model in models:
        for wait in (0, 5, 15):
            time.sleep(wait)
            try:
                return call_llm(prompt, model, schema=schema)
            except Exception as exc:
                msg = str(exc)
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    if model == MODEL_SMART:
                        mark_smart_exhausted()
                    last = exc
                    break
                if "503" not in msg and "UNAVAILABLE" not in msg:
                    raise
                last = exc
    raise last


def route_question(question):
    result = _call(ROUTE_PROMPT.format(question=question), schema=Route)
    return "sql" if result.route.strip().lower() == "sql" else "docs"


def ask(question):
    route = route_question(question)
    if route == "sql":
        r = answer_question(question)
        return {"route": "sql", "ok": r["ok"], "answer": r["rows"], "detail": r["sql"]}
    hits = search_docs(question, k=3)
    if not hits:
        return {"route": "docs", "ok": False, "answer": "No documents are stored yet.", "detail": []}
    context = "\n\n".join(content for _, content, _ in hits)
    answer = _call(DOCS_PROMPT.format(context=context, question=question))
    return {"route": "docs", "ok": True, "answer": answer, "detail": sorted({s for s, _, _ in hits})}
