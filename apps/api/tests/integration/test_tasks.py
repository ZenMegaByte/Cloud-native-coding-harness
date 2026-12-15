import os
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.engine import URL, make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from prprdk_api.config import Settings
from prprdk_api.database import create_database_engine
from prprdk_api.main import create_app

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def migrated_url() -> Iterator[URL]:
    test_url = os.getenv("PRPRDK_TEST_DATABASE_URL")
    if not test_url:
        pytest.skip("Set PRPRDK_TEST_DATABASE_URL to run PostgreSQL integration tests")

    schema = f"prprdk_test_{uuid4().hex}"
    admin_engine = create_database_engine(test_url)
    try:
        with admin_engine.begin() as connection:
            connection.execute(CreateSchema(schema))

        try:
            url = make_url(test_url).update_query_dict(
                {"options": f"-csearch_path={schema}"}
            )
            engine = create_database_engine(url)
            try:
                config = Config(Path(__file__).resolve().parents[4] / "alembic.ini")
                with engine.begin() as connection:
                    config.attributes["connection"] = connection
                    command.upgrade(config, "head")
                    command.check(config)
            finally:
                engine.dispose()
            yield url
        finally:
            with admin_engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
    finally:
        admin_engine.dispose()


@pytest.fixture
def client(migrated_url: URL) -> Iterator[TestClient]:
    settings = Settings(database_url=migrated_url.render_as_string(hide_password=False))
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_created_task_persists_across_app_instances(migrated_url: URL) -> None:
    settings = Settings(database_url=migrated_url.render_as_string(hide_password=False))
    with TestClient(create_app(settings)) as producer:
        created = producer.post(
            "/api/v1/tasks",
            json={"title": "  Review changes  ", "description": "Inspect the patch"},
        )

    assert created.status_code == 201
    task = created.json()
    task_id = UUID(task["id"])
    assert task["title"] == "Review changes"
    assert task["description"] == "Inspect the patch"
    assert task["status"] == "pending"
    assert datetime.fromisoformat(task["created_at"]).utcoffset() is not None

    with TestClient(create_app(settings)) as reader:
        retrieved = reader.get(f"/api/v1/tasks/{task_id}")

    assert retrieved.status_code == 200
    assert retrieved.json() == task


def test_omitted_description_is_null(client: TestClient) -> None:
    response = client.post("/api/v1/tasks", json={"title": "Review changes"})

    assert response.status_code == 201
    assert response.json()["description"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": "Review", "description": "x" * 5_001},
        {"title": "Review", "description": "null\0character"},
        {"title": "Review", "status": "complete"},
    ],
)
def test_create_task_rejects_invalid_payload(
    client: TestClient, payload: dict[str, str]
) -> None:
    assert client.post("/api/v1/tasks", json=payload).status_code == 422


def test_unknown_task_returns_not_found(client: TestClient) -> None:
    response = client.get(f"/api/v1/tasks/{uuid4()}")

    assert response.status_code == 404
    assert response.json() == {"detail": "Task not found"}


def test_task_id_must_be_a_uuid(client: TestClient) -> None:
    assert client.get("/api/v1/tasks/not-a-uuid").status_code == 422
