"""OpenTelemetry spans and Prometheus metrics for the harness.

Spans cover acceptance, each scenario, the planner, each tool call, the judge and the graders. Metric
labels hold only bounded values (variant, category, grader name, error code), never scenario text.
"""

import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter, Histogram

SERVICE = "p37-agent-evaluation-harness"
tracer = trace.get_tracer(SERVICE, "1.0.0")
runs = Counter("p37_runs", "Evaluation runs by verdict", ["variant", "verdict"])
scenarios = Counter("p37_scenarios", "Scenario outcomes", ["category", "status"])
grader_checks = Counter("p37_grader_checks", "Grader verdicts", ["grader", "passed"])
retries = Counter("p37_retries", "Tool attempts scheduled for retry", ["category"])
policy_denials = Counter("p37_policy_denials", "Tool-gate refusals", ["code"])
tokens = Counter("p37_tokens", "Tokens charged by the agent", ["variant"])
run_duration = Histogram(
    "p37_run_duration_seconds",
    "Harness wall time for one evaluation run",
    ["variant"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30),
)


def configure_tracing() -> TracerProvider:
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE}))
    trace.set_tracer_provider(provider)
    if not endpoint:
        return provider
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces"))
    )
    return provider
