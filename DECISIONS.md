# Architecture Decision Record

Record major decisions before implementing them.
New proposals requiring approval must be marked Proposed.

## ADR-001 - PRPRDK technology stack

Status: Accepted

Decision:
Use PostgreSQL, Rust, Python, React, Docker and Kubernetes.

Rationale:
Separate durable state, systems execution, application logic,
user experience and infrastructure management.

Consequence:
Polyglot development increases integration and learning costs.

## ADR-002 - Python and Rust separation

Status: Accepted

Decision:
Python owns APIs, workflows and AI intelligence.
Rust owns sandbox and execution infrastructure.

Communication:
Authenticated gRPC using shared Protobuf contracts.

Consequence:
Cross-language contract testing is required.

## ADR-003 - Equal local and cloud deployment modes

Status: Accepted

Decision:
Local, AWS, Azure and GCP are first-class targets.
Implement local first for cost and development efficiency.

Consequence:
Provider-specific infrastructure must remain behind
appropriate adapters and configuration boundaries.

## ADR-004 - Supporting infrastructure

Status: Accepted

Decision:
Temporal owns workflow durability.
Kafka owns event distribution.
Redis handles ephemeral coordination.
PostgreSQL owns durable application records.

Consequence:
Avoid overlapping responsibility and duplicate scheduling.

## ADR-005 - Modular monorepo

Status: Accepted

Decision:
Maintain Python, Rust, React, contracts, tests and
infrastructure in one repository.

Consequence:
Shared contracts and CI must coordinate multiple toolchains.

## ADR-006 - Human-in-the-loop development

Status: Accepted

Decision:
AI implementation stops after every 2-3 logical sections
for human questions, testing and code review.

Consequence:
Human approval controls progress and architectural changes.

## ADR-007 - Git branching

Status: Accepted

Decision:
Use main, develop and short-lived feature branches.
Require human review before merging.

Consequence:
Keep implementation changes isolated and reviewable.

## ADR-008 - Budget-conscious engineering

Status: Accepted

Decision:
Prefer local infrastructure, mock model providers and
short-lived cloud deployments.

Consequence:
Separate infrastructure load testing from paid model
quality evaluations.

## ADR-009 - Initial Python toolchain

Status: Accepted

Decision:
Use Python 3.12, uv, FastAPI, pytest and Ruff.
Keep the API package, Python version selection, and lockfile in `apps/api`.

Rationale:
Reproducible dependencies and straightforward tooling.

Validation:
M0-B2 passed unit tests and lint checks on Python 3.12.16 in WSL2 and
verified that the health endpoint responds through Uvicorn.

## ADR-010 - Task persistence and migrations

Status: Accepted

Decision:
Store tasks in PostgreSQL 18. Use SQLAlchemy and psycopg for
request-scoped sessions and Alembic for schema changes.

Rationale:
Task creation commits its transaction before returning a response.
An explicit migration command makes schema changes independent of
application startup. The health endpoint stays available as a liveness
check while PostgreSQL is unavailable.

Validation:
Integration tests apply migrations to an isolated PostgreSQL schema,
compare the result with the ORM metadata, and retrieve stored records
through a fresh application instance.

## ADR-011 - Executor bootstrap

Status: Accepted

Decision:
Keep the initial executor as a Rust 2024 binary package in
`services/executor`. Parse environment configuration into typed values
and write structured JSON events to stderr using `tracing`.

Rationale:
The bootstrap can be built and tested on its own. Typed configuration
gives the entry point explicit success and failure paths. JSON fields
give callers stable event names and error kinds to inspect.

Consequence:
The initial subscriber covers synchronous startup. ADR-012 extends
that scope to the daemon lifecycle.

## ADR-012 - Executor daemon lifecycle

Status: Accepted

Decision:
Manage the executor in the repository Cargo workspace and run its
health server on a single-threaded Tokio runtime. The HTTP liveness
route is served by Axum on a loopback address. On Unix, SIGINT and
SIGTERM initiate graceful shutdown with a five-second drain deadline.

Rationale:
The listener has one owner for the duration of the server, and the
current-thread runtime keeps structured events within the subscriber's
scope. The health address and shutdown behavior can be verified by
starting the binary as an independent process.

## ADR-013 - Durable preparation workflows

Status: Accepted

Decision:
Use Temporal for workflow history and scheduling. Submit one preparation
workflow per task UUID, with separate workflow and activity queues.
Bound concurrent tasks per worker and retry the side-effect-free
preparation activity.

Rationale:
Temporal can resume work when an activity worker crashes. The workflow
identifier and reuse policy deduplicate submission while Temporal
retains the execution history. PostgreSQL continues to own task records.

## ADR-014 - Local execution contract and isolation

Status: Accepted

Decision:
Use a shared versioned Protobuf contract for Python-to-Rust execution.
Serve it on a token-protected loopback gRPC listener. Run only approved
executables in disposable Docker containers with fixed resource limits.

Rationale:
Python can request execution and stream results while Rust owns
container creation, timeouts, and cleanup. Labels and deadlines let the
executor reconcile expired containers without touching unrelated Docker
resources. Loopback and Docker controls suit the local development gate.

Consequence:
Shared-kernel isolation limits this backend to controlled workloads.
The preparation workflow and the direct sandbox client are independently
invoked in this milestone.

## ADR-015 - Task creation event outbox

Status: Accepted

Decision:
Write a versioned task creation event to a PostgreSQL outbox in the
same transaction as the task. Use the task UUID as the future Kafka
record key and the event UUID as the identity for deduplication.

Rationale:
A task and its event become durable together. A relay can retry
publication using the original event identity. The event carries only
the task UUID, creation time, initial status, and envelope metadata.
Task contents stay in PostgreSQL.

Consequence:
The write path requires the additive outbox migration. The outbox
starts recording events with tasks created after the upgrade. A
subsequent batch will publish pending rows and handle duplicate delivery.

## ADR-016 - Bounded local patch generation

Status: Accepted

Decision:
Read a pinned Git snapshot through an explicit file allowlist. Give the
editor complete committed text for those files and validate its proposed
replacements. Run declarative checks and ask a separate reviewer to
inspect the candidate patch. Bound model calls, retries, bytes, and time.

Rationale:
Structured edits give the runtime a narrow write policy and let operators
inspect and apply the resulting patch. The scripted and loopback Ollama
providers share the same contract. The check engine uses data and syntax
validation, which suits the initial local evaluation.

## ADR-017 - Local tracing and run metrics

Status: Accepted

Decision:
Export OpenTelemetry from the agent and the Temporal CLI and workers when
configured. Propagate trace context through Temporal. Route traces to
Jaeger and metrics to Prometheus through the local Collector.

Rationale:
One trace ID can connect workflow submission and activity execution.
Agent traces diagnose repair and provider failures. Metrics use bounded
attributes and per-process resource identity, and report tokens supplied
by the provider and hosted inference charges.

## ADR-018 - Owner-scoped developer runs

Use an explicit user-to-key map on the local API. Keep the key in browser
memory and authenticate every fetch, including the event stream. Persist
ownership, inputs and bounded results beside the task in PostgreSQL.
Commit task, ownership and outbox entry atomically. Keep private records
out of the legacy task API even when control access is disabled.

Workers claim only these runs using SKIP LOCKED. Serialize cancellation
and completion on the same row, fail expired work and leave sandbox
lifecycle to Rust. This supports multiple workers without replaying
uncertain outcomes or accepting user commands. The JSON recipe is a
data transform. The sandbox recipes use only fixed argument lists.

## ADR-019 - Local Kubernetes Job executor

Run one Python worker and a native Rust sidecar per replica. A worker
stops claiming work on SIGTERM and drains its current run before the
sidecar exits. Only Rust mounts the scoped Kubernetes identity. Keep
gRPC on loopback and use a dedicated namespace with restricted pod
admission, deny-all networking and quotas for short-lived Jobs.

Use the version-matched kubectl binary with typed JSON construction
and direct process arguments. This preserves the Docker gRPC contract
and central allowlist with no additional Kubernetes SDK. Each request
pays CLI startup and Job scheduling overhead. Log streams are merged
and deadlines include scheduling. The Job deadline and TTL bound
orphan lifetime even after executor failure. Validate these tradeoffs
before increasing concurrency or adding another backend.

## ADR template

Status:
Context:
Decision:
Alternatives:
Rationale:
Consequences:
Validation:
