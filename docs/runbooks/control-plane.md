# Developer control plane

Use a dedicated local PostgreSQL database, Python 3.12 with uv, Node 24+
and the [Rust sandbox](sandbox.md). Keep all listeners on loopback.
This is a trusted developer deployment. Use disposable, non-sensitive
JSON. The database retains inputs, patches, reports and event text.

## Start locally

Set `PRPRDK_DATABASE_URL` as described in the README. In a private shell
create independent keys for the browser user and the executor. The
following commands keep generated values out of shell history.

```sh
export PRPRDK_TEST_KEY="$(openssl rand -hex 32)"
export PRPRDK_CONTROL_USERS="{\"developer\":\"$PRPRDK_TEST_KEY\"}"
export PRPRDK_EXECUTOR_GRPC_ADDR=127.0.0.1:50051
export PRPRDK_EXECUTOR_GRPC_TOKEN="$(openssl rand -hex 32)"
make migrate
make web-build
export PRPRDK_FRONTEND_DIST="$PWD/apps/frontend/dist"
```

Run these three processes with the same configuration. Give only the API
the user map and frontend directory, only the worker and executor the gRPC
variables, and only the API and worker the database URL. The executor
requires a configured Docker engine with `busybox:1.37.0` already pulled.

```sh
cargo run --locked -p prprdk-executor
make control-worker
make api
```

Open http://127.0.0.1:8000 and supply the developer key using a private
clipboard. For live UI edits, `npm --prefix apps/frontend run dev` proxies
API requests from Vite to the same loopback API. The key stays in memory.
Reload or sign out to clear it. Use a unique 64-character lowercase hex
key per username. Never reuse an owner name for another person.

## Exercise the workflow

1. Submit **Format JSON** with an object (up to 8,192 characters). Inspect
   the terminal, test report and downloadable Git patch against `input.json`.
   Duplicate keys, unsafe numeric changes and invalid input fail validation.
   The formatter runs as a bounded data transform in Python. No file is written.
2. Run **Check sandbox identity**. The worker sends a fixed `id` request to
   Rust, streams output and checks for UID 65534.
3. Start **Run a 15 second delay**. Cancel after the command appears and
   verify the cancelled state. Cancellation closes the gRPC stream. Rust
   owns cleanup. The UI records cancellation, not a teardown attestation.

`make web-test` runs these workflows against a running disposable instance
with `PRPRDK_TEST_KEY`. Set `CHROMIUM_PATH` to your Chromium binary or use
Playwright's Chromium. Override `PRPRDK_TEST_ORIGIN` for a different local
port. The test creates persistent records. Use `make test`, `make lint`
and `make test-integration` for API tests as described in the README.

## Data and access

The API accepts a bearer key under `/api/v1/control/tasks`. GET lists
the latest 100 owned runs and lifetime counts. POST creates a task.
GET `/{id}` returns reports and patches. GET `/{id}/events` streams events
from the beginning. POST `/{id}/cancel` cancels queued or running work.
Cross-owner IDs return 404. The original public task router is disabled
while the user map is configured. Without keys the control routes are
unavailable and legacy reads still exclude owned tasks.

Each worker claims one row using PostgreSQL row locks. A later worker
marks abandoned runs failed after 90 seconds to avoid replaying side effects.
Only control-plane tasks are claimed. Temporal preparation and the M5
agent CLI remain separate. This interface has no arbitrary shell,
repository access or paid model invocation. Review retention, TLS,
identity lifecycle and rate limiting before any shared deployment.
