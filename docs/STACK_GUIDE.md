# Stack Guide

## Rust executor

`services/executor` is the Rust execution service package in the
repository's Cargo workspace. It loads configuration, starts a Tokio
runtime, and serves a loopback HTTP liveness endpoint.

Start the daemon from the repository root.

```sh
cargo run --locked --quiet -p prprdk-executor
```

Check liveness from another terminal. The endpoint returns HTTP 200
with `{"status":"ok"}`.

```sh
curl --fail http://127.0.0.1:8081/health
```

Run the Rust checks from the repository root.

```sh
cargo fmt --all -- --check
cargo test --workspace --locked
cargo clippy --workspace --all-targets --locked -- -D warnings
```

Set `PRPRDK_EXECUTOR_LOG_LEVEL` to `off`, `error`, `warn`, `info`,
`debug`, or `trace`. An unset variable defaults to `info`. Logs are
newline-delimited JSON on stderr. `PRPRDK_EXECUTOR_HEALTH_ADDR` accepts
an IPv4 or IPv6 loopback socket address and defaults to
`127.0.0.1:8081`. Port 0 assigns an available port, reported in the
startup event's `health_addr` field. An invalid setting produces an error
event and exits with status 1. The event names the setting and error kind
while omitting the environment value.

On Unix, Ctrl-C (`SIGINT`) or `SIGTERM` begins graceful shutdown.
The daemon stops accepting connections and allows up to five seconds
for them to drain. It exits with status 1 if the deadline expires.

The loader owns the environment strings while parsing borrows them as
`&OsStr`. The resulting `Config` owns a typed log level and socket
address. Configuration errors use `Result` so the entry point can log
the failure and select an exit status. The scoped `tracing` subscriber
covers startup and the single-threaded runtime. The listener is moved
into the server future, which owns it for the lifetime of the daemon.

The opt-in execution endpoint wraps each approved command in a
resource-limited Docker container. Python consumes stdout, stderr, and
exit events through the versioned gRPC contract. See the
[sandbox runbook](runbooks/sandbox.md).

## Python orchestration

The Python 3.12 orchestrator under `services/orchestrator` uses a
separate uv lockfile. Temporal owns durable workflow history and queues.
Workflow and activity workers scale independently, and a stable workflow
identifier associates preparation with an existing task UUID. See the
[orchestration runbook](runbooks/orchestration.md).
