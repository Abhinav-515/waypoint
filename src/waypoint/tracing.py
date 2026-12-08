import os
from contextlib import contextmanager

try:
    from opentelemetry import trace
except ImportError:
    trace = None


@contextmanager
def span(name, **attributes):
    if trace is None:
        yield None
        return

    tracer = trace.get_tracer("waypoint")

    with tracer.start_as_current_span(name) as current:
        for key, value in attributes.items():
            if value is not None:
                current.set_attribute(key, value)

        try:
            yield current
        except Exception as exc:
            current.record_exception(exc)
            current.set_status(trace.Status(trace.StatusCode.ERROR))
            raise


def setup_tracing(service_name="waypoint"):
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint:
        return None

    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        return None

    if trace is None:
        return None

    if isinstance(trace.get_tracer_provider(), TracerProvider):
        return trace.get_tracer_provider()

    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)
    return provider
