# Contributing to PRPRDK

## Development workflow

1. Read PROJECT_STATUS.md.
2. Select the active task in TASKS.md.
3. Inspect the current Git branch and working tree.
4. Create a feature branch from develop when appropriate.
5. Implement a small, focused change.
6. Add relevant tests.
7. Review the Git diff.
8. Obtain human approval.
9. Commit and submit a pull request.

## Permanent branches

main:
Stable, tested releases.

develop:
Integrated development.

## Branch naming

- feature/task-api
- feature/rust-executor
- fix/worker-recovery
- infra/aws
- security/sandbox-isolation
- perf/sandbox-startup
- test/chaos-engineering
- docs/architecture
- refactor/agent-runtime
- release/v1.0.0
- hotfix/critical-failure

Create branches when work begins, not prematurely.

## Commit conventions

Use Conventional Commits.

Examples:

    feat(api): implement task creation
    feat(executor): add sandbox provider
    fix(worker): prevent duplicate execution
    test(api): cover invalid task requests
    docs(architecture): document execution boundary
    perf(sandbox): optimize image provisioning
    chore(repo): initialize project foundation

## Code quality

Python:
Type hints, structured errors, formatting and automated tests.

Rust:
Explicit error handling, cargo fmt, Clippy and cargo test.

TypeScript:
Strict types, reusable components and frontend tests.

## Human review checkpoint

After every 2-3 logical implementation sections:

- Stop implementation.
- Run relevant tests.
- Inspect Git changes.
- Explain architecture and limitations.
- Ask relevant human questions.
- Announce CODE REVIEW TIME.
- Wait for approval.

## Pull request requirements

- Implementation summary.
- Reason for change.
- Files changed.
- Actual test results.
- Security considerations.
- Known limitations.
- Human review confirmation.

## Restrictions

- No unapproved paid infrastructure.
- No committed credentials.
- No force pushes.
- No unauthorized commits or merges by AI agents.
- No fabricated benchmarks or test results.
- No unrelated changes in focused feature branches.
