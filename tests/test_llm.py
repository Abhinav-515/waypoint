from types import SimpleNamespace

import httpx
import httpx2
import pytest

from waypoint import llm


@pytest.mark.parametrize(
    "timeout_type",
    [httpx.ReadTimeout, httpx2.ReadTimeout],
)
def test_call_llm_retries_timeout_then_succeeds(monkeypatch, timeout_type):
    calls = []
    delays = []

    def generate_content(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise timeout_type("request timed out")
        return SimpleNamespace(text="successful response")

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    monkeypatch.setattr(llm, "_get_client", lambda: client)
    monkeypatch.setattr(llm.time, "sleep", delays.append)

    result = llm.call_llm("prompt", "test-model")

    assert result == "successful response"
    assert len(calls) == 2
    assert delays == [5]


@pytest.mark.parametrize(
    "timeout_type",
    [httpx.ReadTimeout, httpx2.ReadTimeout],
)
def test_call_llm_raises_after_timeout_retries(monkeypatch, timeout_type):
    calls = []
    delays = []
    original_error = timeout_type("request timed out")

    def generate_content(**kwargs):
        calls.append(kwargs)
        raise original_error

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    monkeypatch.setattr(llm, "_get_client", lambda: client)
    monkeypatch.setattr(llm.time, "sleep", delays.append)

    with pytest.raises(timeout_type) as exc_info:
        llm.call_llm("prompt", "test-model")

    assert exc_info.value is original_error
    assert len(calls) == 3
    assert delays == [5, 10]


def test_call_llm_does_not_retry_permanent_errors(monkeypatch):
    calls = []
    delays = []

    def generate_content(**kwargs):
        calls.append(kwargs)
        raise ValueError("invalid request")

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    monkeypatch.setattr(llm, "_get_client", lambda: client)
    monkeypatch.setattr(llm.time, "sleep", delays.append)

    with pytest.raises(ValueError, match="invalid request"):
        llm.call_llm("prompt", "test-model")

    assert len(calls) == 1
    assert delays == []


def test_call_llm_retries_transient_503(monkeypatch):
    calls = []
    delays = []

    def generate_content(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise RuntimeError("503 UNAVAILABLE")
        return SimpleNamespace(text="recovered")

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    monkeypatch.setattr(llm, "_get_client", lambda: client)
    monkeypatch.setattr(llm.time, "sleep", delays.append)

    result = llm.call_llm("prompt", "test-model")

    assert result == "recovered"
    assert len(calls) == 2
    assert delays == [5]
