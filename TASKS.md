# Engineering Task Backlog

Legend:
- [ ] Pending
- [x] Completed
- [!] Blocked
- [?] Awaiting human decision

Only implement the currently approved batch.

# Milestone 0 - Foundation

## M0-B1 - Environment and repository assessment

Assessment complete. The human approved proceeding to M0-B2.

- [x] M0-001: Inspect environment.
  - Identify OS, architecture, CPU, RAM and disk space.
  - Check Git, Python, uv, Docker, Rust and Node.js.
  - Report missing tools without installing automatically.

- [x] M0-002: Validate repository.
  - Inspect Git status and branch.
  - Verify directory structure.
  - Validate .gitignore.
  - Preserve existing human changes.
  - Identify missing or empty documentation.

- [x] M0-003: Establish implementation conventions.
  - Propose Python packaging approach.
  - Define linting, formatting and testing conventions.
  - Identify exact next implementation files.
  - Update project status.

### Proposed M0-B2 conventions

- Create one installable FastAPI project in `apps/api` with Hatchling
  and a `src/prprdk_api` layout. Use uv to select Python 3.12, create
  the project environment, and lock dependencies. Track `uv.lock` and
  use locked dependency resolution for repeatable checks.
- Configure Ruff linting and formatting for Python 3.12 in `pyproject.toml`.
  Use `ruff check` and `ruff format --check` for validation. Put pytest
  unit tests under `apps/api/tests`. Use FastAPI's test client to assert
  the status and JSON body of `GET /health` without external services.
- Add ignore rules for local env files, virtual environments, caches,
  and build output before generating them. Keep `.env.example` and the
  lockfile tracked.

| Action | Path |
| --- | --- |
| Add | `apps/api/pyproject.toml` |
| Add | `apps/api/.python-version` |
| Generate | `apps/api/uv.lock` |
| Add | `apps/api/src/prprdk_api/__init__.py` |
| Add | `apps/api/src/prprdk_api/config.py` |
| Add | `apps/api/src/prprdk_api/main.py` |
| Add | `apps/api/tests/test_health.py` |
| Update | `.gitignore` |
| Update | `Makefile` for the test and lint targets |

## M0-B2 - Python application foundation

Complete and approved.

- [x] M0-004: Configure Python project and dependencies.
- [x] M0-005: Implement FastAPI application and configuration.
- [x] M0-006: Implement health endpoint and unit tests.

Acceptance:
Verified local startup with Uvicorn and HTTP 200 from `GET /health`.
`make test` passed 2 tests, and `make lint` passed.

The human approved proceeding through the remaining Milestone 0 batches.

## M0-B3 - PostgreSQL foundation

Complete.

- [x] M0-007: Configure PostgreSQL in Docker Compose.
- [x] M0-008: Implement database connectivity and task model.
- [x] M0-009: Create Alembic migration and integration tests.

Verified PostgreSQL 18.6 startup, the initial migration, and task persistence
after recreating the Compose container with the same named volume.

## M0-B4 - Task API

Complete.

- [x] M0-010: Implement POST /api/v1/tasks.
- [x] M0-011: Implement GET /api/v1/tasks/{task_id}.
- [x] M0-012: Test validation, persistence and error responses.

Verified creation and retrieval through separate API instances, input
validation, and missing-task and database-unavailable responses.

## M0-B5 - Engineering validation

Milestone 0 accepted. First hosted CI run pending.

- [x] M0-013: Establish continuous integration.
- [x] M0-014: Verify reproducible development commands.
- [x] M0-015: Review documentation and complete milestone.

# Milestone 1 - Rust execution service foundation

## M1-B1 - Executor startup foundation

Complete. Awaiting human review.

- [x] M1-001: Inspect the Rust toolchain and initialize the executor Cargo project.
- [x] M1-002: Implement structured configuration and error handling.
- [x] M1-003: Implement structured logging and foundational tests.

Verified the locked build, 7 tests, rustfmt, and Clippy. The bootstrap
exits after validating configuration and logging startup.

## M1-B2 - Daemon lifecycle and health

Complete.

- [x] M1-004: Add the executor to a Cargo workspace and start the Tokio runtime.
- [x] M1-005: Implement signal handling and bounded graceful shutdown.
- [x] M1-006: Serve loopback liveness and verify the running daemon with process tests.

Milestone 1 gate verified. The independent executor process served HTTP
200 and shut down cleanly on SIGINT and SIGTERM. The full workspace
passed 13 tests, rustfmt, Clippy, and a locked build.

# Milestone 2 - Temporal orchestration

- [x] Define and run the durable task preparation workflow and activity.
- [x] Add independently scalable queues, per-worker slots, and idempotent submission.
- [x] Verify concurrency, cancellation, and activity recovery after a worker crash.

The local Temporal service ran multiple workflows and retried an activity
on a replacement worker after the first worker exited abruptly.

# Milestone 3 - gRPC and sandbox execution

- [x] Share versioned Protobuf bindings between the Python client and Rust executor.
- [x] Run approved commands with bounded output, resource limits, and deadlines.
- [x] Verify cancellation, teardown, expiry reconciliation, and applied isolation controls.

The Python client streamed output and exit results from the Rust executor on
a dedicated rootless Docker engine. The local security boundaries and
verification commands are recorded in the sandbox runbook.

# Milestone 4 - Event architecture

## M4-B1 - Task-created event contract and transactional outbox

- [x] Define the versioned event contract and its serialization tests.
- [x] Add an additive migration and write the task and event in one transaction.
- [x] Verify the migration and atomic writes against PostgreSQL.

Verified upgrade over existing task data and atomic commit and rollback
against PostgreSQL 18.6. Awaiting human review.

STOP: CODE REVIEW TIME.

## M4-B2 - Kafka relay and consumer

- [ ] Publish committed outbox rows and record broker acknowledgements.
- [ ] Deduplicate redeliveries by event UUID and verify consumer recovery.
- [ ] Measure consumer lag in the local event pipeline.

## M4-B3 - Redis caching and rate limiting

- [ ] Add Redis-backed caching and rate limits for specified API operations.
- [ ] Verify expiry, recovery, and end-to-end event delivery.

# Milestone 5 - Local agent runtime

- [x] Add scripted and loopback Ollama providers behind a structured interface.
- [x] Inspect committed allowlisted files, validate edits, and bound model calls and time.
- [x] Check candidates, coordinate editor and reviewer roles, and deliver Git patches.
- [x] Evaluate repair, review, path controls, budgets, and patch application.

The local gate uses declarative checks and committed text. The Ollama
client was verified against a loopback HTTP fixture.

# Milestone 6 - Local observability

- [x] Trace agent runs, model calls, checks, and the distributed Temporal path.
- [x] Report run outcomes, latency, token usage, and hosted inference charges.
- [x] Provision the Collector, Jaeger, Prometheus, and Grafana dashboard.
- [x] Verify a successful task and a controlled failure through the local stack.

STOP: CODE REVIEW TIME.

# Milestone 7 - React control plane

- [x] Submit tasks and view owner-scoped platform counts and recent history.
- [x] Stream live events and terminal output, inspect Git diffs and test reports.
- [x] Cancel queued and running tasks, enforce ownership and protect legacy reads.
- [x] Verify the complete local workflow in Chromium against real services.

STOP: CODE REVIEW TIME.

# Milestone 8 - Local Kubernetes

- [x] Build local images and deploy the control plane with Helm on kind.
- [x] Add a selectable Rust Kubernetes Job provider with deadlines and cleanup.
- [x] Enforce resource quotas, namespace isolation, RBAC and network policies.
- [x] Verify simultaneous jobs, graceful scale-down, recovery and the browser workflow.

STOP: CODE REVIEW TIME.

# Future milestones

- [ ] M9: AWS, Azure and GCP.
- [ ] M10: Benchmarking and release.

Expand future tasks only when their milestones become active.
