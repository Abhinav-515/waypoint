from waypoint import agent, gemini_fallback


def test_smart_is_skipped_after_a_429(monkeypatch):
    used = []

    def fake(prompt, model, schema=None):
        used.append(model)
        if model == agent.MODEL_SMART:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return "ok"

    monkeypatch.setattr(agent, "call_llm", fake)
    agent._call("first")
    assert used == [agent.MODEL_SMART, agent.MODEL_FAST]
    used.clear()
    agent._call("second")
    assert used == [agent.MODEL_FAST]


def test_smart_is_tried_again_after_the_skip_expires(monkeypatch):
    gemini_fallback.mark_smart_exhausted()
    assert gemini_fallback.smart_available() is False
    monkeypatch.setattr(gemini_fallback.time, "monotonic", lambda: 10**9)
    assert gemini_fallback.smart_available() is True


def test_503_does_not_mark_smart_exhausted(monkeypatch):
    def fake(prompt, model, schema=None):
        if model == agent.MODEL_SMART:
            raise RuntimeError("503 UNAVAILABLE")
        return "ok"

    monkeypatch.setattr(agent, "call_llm", fake)
    monkeypatch.setattr(agent.time, "sleep", lambda s: None)
    assert agent._call("hi") == "ok"
    assert gemini_fallback.smart_available() is True
