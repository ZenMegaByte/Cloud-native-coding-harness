import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from prprdk_api.events import TaskCreatedV1


def test_task_created_json_schema_matches_model() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    contract = repo_root / "contracts/events/task-created.v1.schema.json"
    assert json.loads(contract.read_text(encoding="utf-8")) == {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        **TaskCreatedV1.model_json_schema(mode="serialization"),
    }


@pytest.mark.parametrize(
    "invalid_fields",
    [
        {"event_type": "task.finished"},
        {"schema_version": 2},
        {"schema_version": True},
        {"occurred_at": "2026-12-16T12:00:00"},
        {"task_id": "invalid-task-id"},
        {"title": "Task content is not part of the event"},
    ],
)
def test_task_created_rejects_invalid_payloads(
    invalid_fields: dict[str, str | int],
) -> None:
    payload = {
        "event_id": "17b85438-d31e-4f5d-bd02-73da8d250c7f",
        "event_type": "task.created",
        "schema_version": 1,
        "occurred_at": "2026-12-16T12:00:00Z",
        "task_id": "647c8c7a-feb4-4feb-bd71-6379a37c3db8",
        "status": "pending",
    }
    assert TaskCreatedV1.model_validate_json(json.dumps(payload)).status == "pending"

    with pytest.raises(ValidationError):
        TaskCreatedV1.model_validate_json(json.dumps(payload | invalid_fields))
