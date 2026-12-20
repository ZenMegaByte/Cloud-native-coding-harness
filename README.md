# PRPRDK - Cloud-Native AI Coding Harness

A distributed AI infrastructure platform for orchestrating
autonomous coding agents across isolated execution environments.

**Status: Early development / project foundation.**

## Mission

Build a platform that accepts repository tasks, analyzes code,
generates modifications, runs tests, repairs failures and
delivers Git patches through a real-time developer control plane.

## Primary technology stack

| Technology | Responsibility |
|---|---|
| PostgreSQL | Durable application state |
| Rust | Execution and sandbox infrastructure |
| Python | Backend, orchestration and AI intelligence |
| React | Developer control plane |
| Docker | Containerization and execution environments |
| Kubernetes | Distributed deployment and scaling |

## Architecture

    React Control Plane
            |
       Python API
            |
     Temporal Workflows
        |         |
    PostgreSQL    AI Agent Runtime
                      |
                    gRPC
                      |
               Rust Executor
                      |
             Isolated Sandboxes

Supporting infrastructure includes Kafka, Redis,
OpenTelemetry, Prometheus and Grafana.

## Deployment targets

Local and cloud deployments are equal product requirements.

| Environment | Status |
|---|---|
| Local Docker Compose | PostgreSQL development service |
| Local Kubernetes | Planned |
| AWS | Planned |
| Azure | Planned |
| GCP | Planned |

## Engineering targets

- 100+ concurrent active agents.
- Warm sandbox readiness under five seconds.
- Durable workflow execution.
- Automated testing and iterative repair.
- Real-time execution monitoring.
- Resource isolation and automatic cleanup.
- Portable multi-cloud deployments.

These are targets, not achieved benchmarks.

## Development

Supported environments:

- Windows + WSL2.
- Arch Linux.
- macOS.

Install Git, Make, uv, Docker, and Docker Compose. Check Docker engine
access with `docker version` before starting PostgreSQL.

1. From the repository root, run `uv sync --project apps/api --locked`.
2. If you do not already have a local configuration, copy `.env.example`
   to `.env`. Set a local `POSTGRES_PASSWORD` and set
   `PRPRDK_DATABASE_URL` to
   `postgresql+psycopg://prprdk:<url-encoded-password>@127.0.0.1:5432/prprdk`.
   Match the username, port, and database in `.env` if you change them.
   A randomly generated hex password works directly in the URL.
3. Run `make dev`, then `make migrate`, then `make api`.
4. Open `http://127.0.0.1:8000/docs` or use the
   [task API examples](docs/API_DOCUMENTATION.md).

The development database and API listen on loopback. `make stop` stops
the Compose service and keeps the database volume. PostgreSQL image
initialization settings apply when the volume is first created.

### Checks

- `make test` runs the unit tests without PostgreSQL.
- `make lint` checks API and migration linting and formatting.
- For `make test-integration`, export `PRPRDK_TEST_DATABASE_URL` with a
  PostgreSQL URL for a test database. The database user needs permission
  to create schemas. The tests migrate and clean up a temporary schema.

The same migration, API, and test commands work with a locally available
PostgreSQL server. Export `PRPRDK_DATABASE_URL` for that server and start
at `make migrate`. Run `make help` for the command list.

## Documentation

- [Local Temporal workflows and workers](docs/runbooks/orchestration.md)
- [Local gRPC and Docker sandbox setup](docs/runbooks/sandbox.md)
- [Local coding agent and Git patch evaluation](docs/runbooks/agent-runtime.md)
- [React control plane and task worker](docs/runbooks/control-plane.md)
- [Local Kubernetes deployment and isolation checks](docs/runbooks/kubernetes.md)
- [Tracing, metrics, and Grafana](docs/runbooks/observability.md)
- AGENTS.md: concise AI implementation instructions.
- PROJECT_STATUS.md: current implementation status.
- ROADMAP.md: development milestones.
- TASKS.md: implementation backlog.
- DECISIONS.md: architecture decisions.
- SECURITY.md: security requirements.
- KNOWN_ISSUES.md: limitations and blockers.
- CONTRIBUTING.md: development and review workflow.
- docs/HUMAN_HANDBOOK.md: human learning guide.
- docs/AI_ENGINEERING_PLAYBOOK.md: agent engineering guide.
- docs/STACK_GUIDE.md: PRPRDK technology architecture.
- docs/API_DOCUMENTATION.md: local health and task API reference.

## Project philosophy

Correctness before optimization.
Evidence before performance claims.
Security before public availability.
Engineering understanding before automation.
