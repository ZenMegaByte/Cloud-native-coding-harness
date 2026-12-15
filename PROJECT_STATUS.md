# Project Status

## Current milestone

Milestone 0 - Repository and development foundation.

M0-B1 through M0-B5 complete locally. Awaiting milestone review.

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

## Current batch

M0-B5: Engineering validation. Awaiting milestone review.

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

## Test status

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

## Human approval

The human approved M0-B2 and the local branch replacement, then approved
completing the remaining defined Milestone 0 batches together.

## Next action

Review Milestone 0 and verify the first hosted CI run when a pull request
is opened. The next milestone is the Rust execution service foundation.

## Last implementation handoff

Milestone 0 delivered a local FastAPI service with PostgreSQL-backed
tasks, migrations, setup documentation, and automated checks on
`feature/python-foundation`.
