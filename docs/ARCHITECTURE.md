# Architecture

## Event architecture

PostgreSQL owns task records. Temporal owns workflow history. Kafka is
the distribution layer for events, and Redis is the coordination layer
for caching and rate limiting.

### Task creation

`POST /api/v1/tasks` writes the task and its `task.created` event to
PostgreSQL in one transaction. HTTP 201 follows the commit. New events
start with `published_at` unset. The partial index over
`(occurred_at, event_id)` supports scanning pending events.

The [version 1 contract](../contracts/events/task-created.v1.schema.json)
includes the event UUID, event type, schema version, task UUID,
creation timestamp, and initial status. Titles and descriptions stay
in the task record. Future Kafka records will use the task UUID as
their key. Consumers can use the event UUID to recognize redeliveries.

### Relay and consumer design

M4-B2 will publish pending rows and mark them published after Kafka
acknowledges them. A crash between acknowledgement and the PostgreSQL
update can cause a retry with the same event UUID. Consumers will need
durable deduplication before advancing their offsets.
[Transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html)

### Local verification

Apply the additive outbox migration with `make migrate` before running
the updated API. Existing tasks remain readable and the outbox tracks
tasks created after the upgrade. `make test` checks the versioned
contract, and `make test-integration` checks PostgreSQL commit and
rollback behavior. Use the test database setup in [README](../README.md#checks).
