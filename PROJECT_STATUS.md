# Project Status

## Current milestone

Milestone 8 - Local Kubernetes.

The control plane and local Kubernetes deployment are verified and awaiting review.

## Development environment

- Primary: Womarchy / Arch Linux inside WSL2 on Windows.
- Additional targets: native Arch Linux and macOS.
- Daily development commitment: five hours.
- Budget: minimal.

## Current progress

- [x] Project mission defined.
- [x] PRPRDK technology stack selected.
- [x] Python and Rust responsibilities defined.
- [x] Local/cloud deployment requirements defined.
- [x] Initial Git branching policy defined.
- [x] Initial repository documentation populated.
- [x] Repository structure verified.
- [x] Git branches verified. `develop` and `feature/python-foundation` are in place locally.
- [ ] Engineering handbooks populated and verified.
- [x] WSL2 environment and tool versions inspected.
- [x] Docker Compose verified with an isolated rootless engine in WSL2.
- [x] Python toolchain configured.
- [x] Automated test foundation established.
- [x] FastAPI application startup and health endpoint verified locally.
- [x] PostgreSQL connected and migrations verified.
- [x] Task API implemented and tested.
- [x] CI workflow configured and validated locally.
- [x] Rust executor Cargo project initialized.
- [x] Executor startup configuration, errors, and structured logs tested.
- [x] Cargo workspace and Tokio runtime configured.
- [x] Executor liveness and graceful shutdown verified.
- [x] Temporal worker pools, deduplication, cancellation, and crash recovery verified.
- [x] Python-to-Rust gRPC and Docker sandbox resource controls verified.
- [x] Versioned task-created contract and transactional outbox verified.
- [x] Bounded patch generation and editor-reviewer repair verified.
- [x] Distributed Temporal traces and the local observability stack verified.
- [x] React task submission, live output, patch review and cancellation verified.
- [x] Local Helm deployment, Kubernetes sandbox Jobs and worker scaling verified.

## Current batch

Milestone 8 - Local deployment and bounded Kubernetes execution.

### M0-B1 assessment findings

- WSL2 session reports Omarchy 4.0.4 (Arch-based), distro `archlinux2`,
  kernel `6.18.58.1-microsoft-standard-WSL2`, and `x86_64`.
  WSL exposes 32 logical CPUs on an Intel Core i9-14900HX, 11 GiB RAM,
  and 4.9 GiB swap. The project is on ext4 with 926 GiB available at inspection.
- Available on PATH: Git 2.55.0, Python 3.14.7, uv 0.13.15,
  Docker 29.7.2, Docker Compose 5.5.1, Rust and Cargo 1.100.1,
  Node.js 26.13.1, and npm 11.20.0. Offline `uv python find 3.12`
  found no Python 3.12 interpreter for proposed ADR-009.
- The default Docker context received permission denied on
  `/var/run/docker.sock`. The default socket remains inaccessible from
  the development session.
- At assessment, `main` matched the cached `origin/main` ref. Local
  branches `Dev`, `Dev-Macintosh`, and `Dev-win` all pointed to that
  same commit. The checkout already had unstaged edits in 10 files.
- The expected monorepo directories exist. The API, frontend, executor,
  and test directories are scaffolds. The README's documentation paths
  exist, but all nine top-level Markdown files under `docs/`, the stack
  ADR, and the GitHub pull request template are empty.
- At assessment, `.gitignore` was empty. `.env.example` and `compose.yaml`
  are empty placeholders.

### M0-B2 implementation

- Replaced the three legacy local branches with `develop` and
  `feature/python-foundation`, both based on the existing `main` tip.
- Created the installable FastAPI package under `apps/api` with a
  uv-managed Python 3.12.16 environment and a lockfile. Added Ruff,
  pytest, and ignore rules for local config and generated files.
- From the repository root, run
  `uv run --project apps/api --locked uvicorn prprdk_api.main:app`.
  `GET /health` returns HTTP 200 and `{"status":"ok"}`. The
  `PRPRDK_API_TITLE` environment variable overrides the application title.

### M0-B3 through M0-B5 implementation

- Added a loopback-only PostgreSQL 18.6 service in Compose, a named data
  volume, and an Alembic migration for the task table.
- Added task creation and retrieval with request-scoped SQLAlchemy
  sessions. The API commits task creation before returning HTTP 201.
- Documented local setup, migrations, and task endpoints. Added a
  GitHub Actions workflow with a PostgreSQL service for integration tests.

### M1-B1 implementation

- Initialized the Rust 2024 binary package `prprdk-executor` in
  `services/executor` with a Cargo lockfile. Verified on WSL2 with
  Rust and Cargo 1.100.1, rustfmt, and Clippy.
- Added typed log-level configuration, explicit configuration errors,
  and JSON startup and error events on stderr.
- Documented executor commands and ownership decisions in the Rust
  section of `docs/STACK_GUIDE.md`.

### M1-B2 implementation

- Added the repository Cargo workspace and moved the lockfile to its root.
- The executor runs on Tokio and serves `GET /health` with Axum. Its
  default bind address is `127.0.0.1:8081` and configuration accepts
  loopback addresses only.
- The daemon handles SIGINT and SIGTERM on Unix, stops accepting
  connections, and allows up to five seconds for them to drain.

### Milestones 2 and 3 implementation

- The Python orchestrator runs a Temporal preparation workflow with
  independent workflow and activity queues, bounded worker slots, and
  one workflow ID per task UUID. The CLI can submit, inspect, and cancel a
  workflow.
- The Rust executor offers an opt-in token-protected loopback gRPC service.
  The Python client streams output and receives the command exit result.
  The Docker backend owns isolation, deadlines, and teardown.
- The preparation workflow and sandbox command are separate entry points.
  Local startup, tests, and configuration are documented in the
  orchestration and sandbox runbooks.

### M4-B1 implementation

- Task creation commits one pending `task.created` event with the task
  in PostgreSQL. The event carries identifiers, a timestamp, and initial
  status. Titles and descriptions stay in the task record.
- Alembic revision `20261216_0002` adds the outbox and a partial index
  for pending events. The event architecture guide records the contract,
  migration command, and the relay's retry and deduplication model.

### Milestones 5 and 6 implementation

- The local agent reads a pinned Git snapshot and restricts edits to an
  explicit file allowlist. Scripted or local Ollama responses drive the
  editor and reviewer roles. Declarative checks and run budgets govern
  patch delivery.
- Opt-in OpenTelemetry records agent attempts and propagates trace
  context across the Temporal CLI and separate worker processes.
  The Collector routes traces to Jaeger and exposes metrics to Prometheus.
  Grafana provisions the agent dashboard.

### Milestone 7 implementation

- Migration `20261218_0003` attaches private runs to tasks. PostgreSQL
  stores events, check results and patches. A separate worker claims runs.
- The React UI uses bearer-authenticated fetches and event streams.
  See [local setup and access boundaries](docs/runbooks/control-plane.md).

### Milestone 8 implementation

- The Helm chart runs the API, PostgreSQL, Python workers and native
  Rust sidecars on kind. A dedicated namespace isolates sandbox Jobs.
- The [Kubernetes runbook](docs/runbooks/kubernetes.md) covers image
  loading, deployment, smoke tests and worker scaling.

## Test status

### Milestone 0

- `make test` passed 3 unit tests. `make test-integration` passed 10
  integration tests against both a temporary native PostgreSQL 18.6
  instance and the Compose service.
- `make lint` passed Ruff lint and formatting checks.
- `uv lock --check` passed. Alembic upgrade and model metadata checks passed.
- `make api` started Uvicorn and served `GET /health` with HTTP 200.
- Compose startup, migration, and persistence across container recreation
  were verified with the temporary rootless engine.
- `actionlint` passed. The first hosted GitHub Actions run is pending.
- `git diff --check` passed.
- Before advancing from `4e11444`, reran the 3 unit tests, Ruff, the uv
  lock check, Compose configuration validation, and `actionlint`.
  Confirmed that the accepted commit contains the previously tested
  migration, persistence tests, and API routes. The PostgreSQL results
  are from Milestone 0 because the default Docker socket still denies
  access. GitHub listed no hosted runs for the accepted commit.

### Milestone 1

- `cargo test --workspace --locked` passed 8 unit tests and 5 process
  tests on WSL2, including live health requests, bind errors, and graceful
  shutdown on SIGINT and SIGTERM.
- The locked build, rustfmt check, and Clippy with warnings denied passed.

### Milestones 2 and 3

- `make test-orchestration` passed 3 tests against a local Temporal
  server, including recovery after an abrupt activity worker exit.
- `PRPRDK_TEST_DOCKER=1 make test-sandbox` passed 4 tests against a
  temporary rootless Linux Docker engine with delegated cgroup v2
  controllers. Tests verified authentication, actual resource limits,
  streaming, timeout and disconnect cleanup, and expiry reconciliation.
- Rust passed 13 tests, the locked build, formatting, and Clippy with
  warnings denied. The 3 existing API unit tests and both Python lint
  targets passed.
- CLI smoke tests verified separate Temporal worker processes, workflow
  submission and results, sandbox stdout, and sandbox timeout exit 124.

### Milestone 4

- `make test` passed 10 API unit tests and `make lint` passed.
- `make test-integration` passed 12 tests on a temporary PostgreSQL 18.6
  instance, including event persistence and rollback on outbox failure.
- Upgraded from `20261215_0001` with an existing task. The task remained
  readable, the new outbox started empty, and `alembic check` passed.

### Milestones 5 and 6

- `make test-agent` passed 8 tests covering Git patches, repair, path
  admission, budgets, the Ollama HTTP adapter, and telemetry.
- A CLI smoke test produced a Git-applicable patch against the committed
  PRPRDK README.
- `make test-orchestration` passed 4 tests. The distributed trace test
  matched one trace ID across the CLI and both worker processes.
- A temporary rootless Docker engine ran the observability stack.
  Grafana provisioned the dashboard, Prometheus scraped agent outcomes,
  latency and cost metrics, and Jaeger returned success and failure traces.
- The 10 API unit tests, 13 Rust tests, lint, formatting, and both new
  uv lock checks passed.

### Milestone 7

- 17 API unit tests and 13 PostgreSQL integration tests passed, including
  control access, ownership, SSE, cancellation and legacy route isolation.
- Ruff, uv lock checks, TypeScript and Vite production build passed.
- Chromium passed a full workflow using local PostgreSQL and the Rust
  Docker executor, including cancellation and a mobile width check.

### Milestone 8

- Built both local images and installed the release on a private kind
  0.33 cluster with Kubernetes 1.37. A fresh second release started
  with zero restarts and passed the full Chromium workflow.
- Verified RBAC denials, blocked sandbox API egress, PID and memory
  enforcement, UID, literal argument handling, exit 124 and Job removal.
- Two concurrent delay Jobs completed during a scale-down from two
  workers to one. Scaling back to two restored both ready replicas.
- 14 Rust tests, 4 Docker regression tests, 17 API unit tests and 13
  PostgreSQL integration tests passed. Helm lint and template rendering,
  Rust formatting, Clippy with warnings denied and Ruff passed.

## Human approval

The human approved M0-B2 and the local branch replacement, then approved
completing the remaining defined Milestone 0 batches together.
The human accepted Milestone 0, approved M1-B1, and authorized completing
Milestone 1.
The human reviewed and accepted Milestones 2 and 3 and authorized
starting Milestone 4.
The human authorized moving to Milestones 5 and 6 on the M4-B1 baseline.

The human requested Milestones 7 and 8 on separate branches.

## Next action

Review M7 and M8, including owner access and the Kubernetes isolation
boundaries. M4-B2 and M4-B3 remain open. M9 requires separate approval.

## Last implementation handoff

Milestone 8 uses `feature/kubernetes` and depends on the M7 control plane.
Use the dedicated kind runbook. No cloud infrastructure is required.
