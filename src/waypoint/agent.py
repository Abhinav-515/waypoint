import logging
import time

from pydantic import BaseModel

from waypoint import cache
from waypoint.config import MODEL_FAST, MODEL_SMART
from waypoint.gemini_fallback import mark_smart_exhausted, smart_available
from waypoint.guardrails import GuardrailError, guard_input, guard_output
from waypoint.llm import call_llm
from waypoint.memory import search_docs
from waypoint.sql_agent import answer_question
from waypoint.tracing import span

logger = logging.getLogger(__name__)


class Route(BaseModel):
    route: str


ROUTE_PROMPT = """Decide how to answer a question for a customer-support analytics assistant.
The database contains only two tables: customers (id, name, plan) and orders (id, customer, item, amount, status, date).
- Reply "sql" only if the question can be answered from those two tables (counts, totals, lists or rankings of customers or orders).
- Reply "docs" if it mentions a report, document or policy, or asks about anything those tables do not hold
  (regions, refund rates, shipping, plans, how things work, figures from a report).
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
                if not any(
                    code in msg
                    for code in ("503", "UNAVAILABLE", "504", "DEADLINE_EXCEEDED")
                ):
                    raise
                last = exc
    raise last


def route_question(question):
    result = _call(ROUTE_PROMPT.format(question=question), schema=Route)
    return "sql" if result.route.strip().lower() == "sql" else "docs"


def ask(question):
    with span("agent.ask", agent_question_chars=len(question)):
        try:
            question = guard_input(question).text
        except GuardrailError as exc:
            return {"route": "blocked", "ok": False, "answer": str(exc), "detail": []}

        with span("cache.lookup"):
            try:
                cached = cache.lookup(question)
                if cached is not None:
                    return {
                        "route": "docs",
                        "ok": True,
                        "answer": cached["answer"],
                        "detail": cached["sources"],
                        "cached": True,
                    }
            except Exception:
                logger.warning(
                    "Semantic cache lookup failed; continuing without cache",
                    exc_info=True,
                )

        with span("agent.route"):
            route = route_question(question)

        if route == "sql":
            with span("sql.answer"):
                r = answer_question(question)
            return {
                "route": "sql",
                "ok": r["ok"],
                "answer": r["rows"],
                "detail": r["sql"],
            }

        with span("documents.search"):
            hits = search_docs(question, k=3)

        if not hits:
            return {
                "route": "docs",
                "ok": False,
                "answer": "No documents are stored yet.",
                "detail": [],
            }

        context = "\n\n".join(content for _, content, _ in hits)
        answer = guard_output(
            _call(DOCS_PROMPT.format(context=context, question=question))
        ).text
        sources = sorted({s for s, _, _ in hits})

        with span("cache.store"):
            try:
                cache.store(question, answer, sources)
            except Exception:
                logger.warning(
                    "Semantic cache storage failed; returning the answer",
                    exc_info=True,
                )

        return {"route": "docs", "ok": True, "answer": answer, "detail": sources}
