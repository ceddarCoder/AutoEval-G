import os
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from contextlib import contextmanager

_tracer: trace.Tracer | None = None


def setup_otel(service_name: str = "autoevalg"):
    global _tracer
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=endpoint, insecure=True)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    _tracer = trace.get_tracer(service_name)
    return _tracer


def get_tracer() -> trace.Tracer:
    global _tracer
    if _tracer is None:
        _tracer = setup_otel()
    return _tracer


@contextmanager
def trace_node(node_name: str, job_id: str, run_id: str, step_index: int):
    tracer = get_tracer()
    with tracer.start_as_current_span(node_name) as span:
        span.set_attribute("job_id", job_id)
        span.set_attribute("run_id", run_id)
        span.set_attribute("step_index", step_index)
        span.set_attribute("node_name", node_name)
        ctx = trace.get_current_span().get_span_context()
        trace_id = format(ctx.trace_id, "032x") if ctx.trace_id else ""
        span_id = format(ctx.span_id, "016x") if ctx.span_id else ""
        yield span, trace_id, span_id
