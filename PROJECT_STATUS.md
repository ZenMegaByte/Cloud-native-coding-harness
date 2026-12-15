# Project Status

## Current milestone

Milestone 0 - Repository and development foundation.

M0-B2 complete. Awaiting human review before M0-B3.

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
- [ ] Docker connectivity verified.
- [x] Python toolchain configured.
- [x] Automated test foundation established.
- [x] FastAPI application startup and health endpoint verified locally.
- [ ] PostgreSQL connected.
- [ ] Task API implemented.

## Current batch

M0-B2: Python application foundation. Awaiting human review.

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
  `/var/run/docker.sock` during both batches. Engine connectivity is unverified.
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

## Test status

- `make test` passed 2 tests covering the health endpoint and title configuration.
- `make lint` passed Ruff lint and formatting checks.
- `uv lock --check` passed, and the API wheel built successfully.
- A live Uvicorn smoke test confirmed HTTP 200 and the expected JSON body.
- `git check-ignore` confirmed the sample local paths are ignored and the
  environment template and lockfile remain visible to Git.
- `git diff --check` passed.

## Human approval

The human approved M0-B2 and the local branch replacement.

## Next action

Review M0-B2. M0-B3 covers PostgreSQL, Compose, and the first migration.
PostgreSQL integration verification requires access to the Docker engine.

## Last implementation handoff

M0-B2 delivered the local Python toolchain, FastAPI application,
health endpoint, and automated checks on `feature/python-foundation`.
