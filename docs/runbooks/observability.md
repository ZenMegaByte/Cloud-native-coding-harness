# Local observability

## Start the stack

Use a local Docker engine and run these commands from the repository
root. The OpenTelemetry Collector accepts OTLP over HTTP. It exports
metrics for Prometheus to scrape and forwards traces to Jaeger.
Grafana provisions a dashboard and both data sources.
[OpenTelemetry Python exporters](https://opentelemetry.io/docs/languages/python/exporters/)
[Grafana provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/)

```sh
export PRPRDK_GRAFANA_PASSWORD="$(openssl rand -hex 24)"
make observability-up
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318
```

| Local service | Default address |
| --- | --- |
| OTLP HTTP | `http://127.0.0.1:4318` |
| Prometheus | `http://127.0.0.1:9090` |
| Grafana | `http://127.0.0.1:3000` |
| Jaeger | `http://127.0.0.1:16686` |

Sign in to Grafana as `admin` with the configured password and open the
**PRPRDK Agent Runtime** dashboard. Keep the same environment when running
`make observability-down`. The Compose file exposes the services on loopback.

## Follow a task

Run the [agent demo](agent-runtime.md#try-it-with-a-scripted-model) from
the shell with the OTLP endpoint set. Its stderr report exposes a trace
ID that you can open at `http://127.0.0.1:16686/trace/<trace-id>`. The
trace contains repository reads, model calls, and check results.

The [Temporal runbook](orchestration.md) has a separate distributed
example. Set the OTLP endpoint before starting each worker and before
submitting a task. Run the worker roles in separate processes to see
the CLI, workflow worker, and activity worker linked by one trace ID.
The submit response includes that ID when telemetry is enabled.
[Temporal tracing interceptor](https://python.temporal.io/temporalio.contrib.opentelemetry.TracingInterceptor.html)

## Diagnose a controlled failure

Run the agent demo with `--attempts 1`. Its staged invalid Python
proposal fails the check. The report shows `attempts_exhausted` and the
root span records an error. Use the `agent.checks` span to inspect the
failure count without copying task text into telemetry.

The dashboard shows runs by outcome, latency, provider calls, reported
tokens, and hosted inference charges. Local and scripted providers have
zero hosted inference charges. Unknown token counts appear as null in the
run report. Process identities keep short-lived runs distinct, and the
Collector keeps their metric samples for five minutes. The local Jaeger
service uses transient trace storage.

Telemetry starts when `OTEL_EXPORTER_OTLP_ENDPOINT` is set. Task text,
file contents, patches, and model replies are excluded from agent spans
and metric labels. Use a collector you control.
