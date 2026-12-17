# Local Task API

The Milestone 0 API is a single-user development service at
`http://127.0.0.1:8000`. Use `make migrate` to prepare PostgreSQL
and `make api` to start the service.

| Method and route | Result |
| --- | --- |
| `GET /health` | HTTP 200 with `{"status":"ok"}` while the API process is serving requests. |
| `POST /api/v1/tasks` | HTTP 201 with the newly stored task. |
| `GET /api/v1/tasks/{task_id}` | HTTP 200 with the stored task, or 404 for an unknown UUID. |

Create a task with a title and optional description.

```sh
curl --fail-with-body -X POST http://127.0.0.1:8000/api/v1/tasks \
  -H 'Content-Type: application/json' \
  -d '{"title":"Review changes","description":"Inspect the patch"}'
```

The response includes the UUID, title, description, status `pending`,
and creation timestamp. Use the returned UUID with
`GET /api/v1/tasks/{task_id}` to retrieve the record.

Task creation also records a durable event in the same PostgreSQL
transaction. See the [event architecture](ARCHITECTURE.md#event-architecture).

Titles are trimmed and must contain 1–200 characters. Descriptions can
be null and are limited to 5,000 characters. Invalid request bodies and
malformed UUIDs return HTTP 422. Task routes return HTTP 503 when the
database is unconfigured or the connection is unavailable.
