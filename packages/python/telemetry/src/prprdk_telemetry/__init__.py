"""Local OTLP configuration for PRPRDK Python processes."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import uuid4

from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.metrics import Meter, NoOpMeterProvider
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import NoOpTracerProvider, Tracer


@dataclass(frozen=True)
class Telemetry:
    tracer: Tracer
    meter: Meter
    enabled: bool = True

    @classmethod
    def disabled(cls) -> "Telemetry":
        return cls(
            NoOpTracerProvider().get_tracer("prprdk"),
            NoOpMeterProvider().get_meter("prprdk"),
            enabled=False,
        )


@contextmanager
def open_telemetry(service_name: str) -> Iterator[Telemetry]:
    if not os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        yield Telemetry.disabled()
        return

    resource = Resource.create(
        {SERVICE_NAME: service_name, "service.instance.id": str(uuid4())}
    )
    traces = TracerProvider(resource=resource, shutdown_on_exit=False)
    traces.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(timeout=3)))
    try:
        reader = PeriodicExportingMetricReader(
            OTLPMetricExporter(timeout=3), export_interval_millis=5_000
        )
        meters = MeterProvider(
            resource=resource, metric_readers=[reader], shutdown_on_exit=False
        )
        try:
            yield Telemetry(traces.get_tracer("prprdk"), meters.get_meter("prprdk"))
        finally:
            meters.shutdown(timeout_millis=5_000)
    finally:
        traces.shutdown()
