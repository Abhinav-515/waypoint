from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from waypoint import tracing


class FakeSpan:
    def __init__(self):
        self.attributes = {}
        self.exceptions = []
        self.status = None

    def set_attribute(self, key, value):
        self.attributes[key] = value

    def record_exception(self, exc):
        self.exceptions.append(exc)

    def set_status(self, status):
        self.status = status


class FakeTracer:
    def __init__(self, current):
        self.current = current

    @contextmanager
    def start_as_current_span(self, name):
        self.name = name
        yield self.current


def test_span_records_attributes(monkeypatch):
    current = FakeSpan()
    tracer = FakeTracer(current)
    fake_trace = SimpleNamespace(get_tracer=lambda name: tracer)

    monkeypatch.setattr(tracing, "trace", fake_trace)

    with tracing.span("test.operation", model="test-model", ignored=None):
        pass

    assert tracer.name == "test.operation"
    assert current.attributes == {"model": "test-model"}


def test_span_records_exception_and_reraises(monkeypatch):
    current = FakeSpan()
    tracer = FakeTracer(current)
    fake_trace = SimpleNamespace(
        get_tracer=lambda name: tracer,
        Status=lambda status: status,
        StatusCode=SimpleNamespace(ERROR="ERROR"),
    )

    monkeypatch.setattr(tracing, "trace", fake_trace)

    error = ValueError("expected failure")

    with (
        pytest.raises(ValueError, match="expected failure"),
        tracing.span("test.failure"),
    ):
        raise error

    assert current.exceptions == [error]
    assert current.status == "ERROR"


def test_span_without_opentelemetry(monkeypatch):
    monkeypatch.setattr(tracing, "trace", None)

    with tracing.span("test.noop") as current:
        assert current is None


def test_setup_tracing_without_endpoint(monkeypatch):
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)

    assert tracing.setup_tracing() is None
