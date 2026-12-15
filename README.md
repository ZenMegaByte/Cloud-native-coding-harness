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
| Local Docker Compose | Planned |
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

Setup instructions will be added during Milestone 0.

Run `make help` to see currently available repository commands.

## Documentation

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

## Project philosophy

Correctness before optimization.
Evidence before performance claims.
Security before public availability.
Engineering understanding before automation.
