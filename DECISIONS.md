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

## ADR template

Status:
Context:
Decision:
Alternatives:
Rationale:
Consequences:
Validation:
