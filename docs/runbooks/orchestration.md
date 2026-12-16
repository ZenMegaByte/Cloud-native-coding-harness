# Local Temporal orchestration

Use Python 3.12 through uv and the Temporal CLI. Start the local service
from the repository root. The SQLite file keeps workflow history across
server restarts. [Temporal CLI server reference](https://docs.temporal.io/cli/command-reference/server)

```sh
mkdir -p .temporal
temporal server start-dev --ip 127.0.0.1 --db-filename .temporal/dev.db
```

Start workers in another terminal.

```sh
uv run --project services/orchestrator --locked prprdk-orchestrator worker
```

Submit a preparation workflow using a task UUID. Use the same UUID to
inspect the run, retrieve its result, or request cancellation.

```sh
task_id=$(python -c 'from uuid import uuid4; print(uuid4())')
uv run --project services/orchestrator --locked prprdk-orchestrator submit "$task_id"
uv run --project services/orchestrator --locked prprdk-orchestrator status "$task_id"
uv run --project services/orchestrator --locked prprdk-orchestrator result "$task_id"
```

Use `prprdk-orchestrator cancel <task-uuid>` with the same uv command
prefix while a workflow is running.

A preparation workflow validates the UUID and returns a durable
`prepared` result. Start it explicitly from this CLI. The task API
continues to own PostgreSQL task records.

| Setting | Default |
| --- | --- |
| `PRPRDK_TEMPORAL_ADDRESS` | `127.0.0.1:7233` |
| `PRPRDK_TEMPORAL_NAMESPACE` | `default` |
| `PRPRDK_TEMPORAL_QUEUE_PREFIX` | `prprdk` |
| `PRPRDK_TEMPORAL_WORKFLOW_SLOTS` | 8 per workflow worker |
| `PRPRDK_TEMPORAL_ACTIVITY_SLOTS` | 4 per activity worker |

`worker --role workflow` and `worker --role activity` let the pools
scale separately. Temporal keeps excess work queued until a worker has
capacity. A stable workflow ID deduplicates submission for the same
task within the namespace's retention window. The preparation activity
can be retried because it has no external side effects.

`make test-orchestration` runs concurrent submissions, cancellation,
and a recovery test that terminates an activity worker mid-task. The
tests start a temporary development server. Set
`PRPRDK_TEST_TEMPORAL_CLI` to reuse an installed Temporal CLI binary.
