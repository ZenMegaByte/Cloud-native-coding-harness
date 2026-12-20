import json
import os
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from prprdk_api.config import Settings
from prprdk_api.database import create_database_engine
from prprdk_api.events import TaskCreatedV1
from prprdk_api.main import create_app
from prprdk_api.models import OutboxEvent, Task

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


def test_task_creation_commits_one_pending_outbox_event(
    client: TestClient, migrated_url: URL
) -> None:
    response = client.post(
        "/api/v1/tasks",
        json={"title": "Private task title", "description": "Private task description"},
    )
    assert response.status_code == 201
    created = response.json()
    task_id = UUID(created["id"])

    engine = create_database_engine(migrated_url)
    try:
        with Session(engine) as session:
            row = session.scalars(
                select(OutboxEvent).where(OutboxEvent.task_id == task_id)
            ).one()
            event = TaskCreatedV1.model_validate_json(json.dumps(row.payload))
            assert row.published_at is None
            assert event.event_id == row.event_id
            assert event.task_id == task_id
            assert (
                event.occurred_at
                == row.occurred_at
                == datetime.fromisoformat(created["created_at"])
            )
            assert event.status == created["status"]
            assert "title" not in row.payload and "description" not in row.payload
    finally:
        engine.dispose()


def test_failed_outbox_insert_rolls_back_the_task(migrated_url: URL) -> None:
    engine = create_database_engine(migrated_url)
    count_events = select(func.count()).select_from(OutboxEvent)
    title = f"Task whose event fails {uuid4()}"
    try:
        with engine.begin() as connection:
            existing_events = connection.scalar(count_events)
            connection.execute(
                text(
                    "ALTER TABLE outbox_events ADD CONSTRAINT reject_test_event CHECK (false) NOT VALID"
                )
            )
        try:
            settings = Settings(
                database_url=migrated_url.render_as_string(hide_password=False)
            )
            with TestClient(
                create_app(settings), raise_server_exceptions=False
            ) as client:
                response = client.post("/api/v1/tasks", json={"title": title})

            assert response.status_code == 500
            with Session(engine) as session:
                assert (
                    session.scalar(select(Task.id).where(Task.title == title)) is None
                )
                assert session.scalar(count_events) == existing_events
        finally:
            with engine.begin() as connection:
                connection.execute(
                    text("ALTER TABLE outbox_events DROP CONSTRAINT reject_test_event")
                )
    finally:
        engine.dispose()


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


def test_private_runs(migrated_url: URL, monkeypatch):
    import asyncio

    from sqlalchemy.orm import sessionmaker

    from prprdk_api.control_worker import run_one

    settings = Settings(database_url=migrated_url.render_as_string(hide_password=False))
    url = "/api/v1/control/tasks"
    users = {"alex": "a" * 64, "sam": "b" * 64}
    monkeypatch.setenv("PRPRDK_CONTROL_USERS", json.dumps(users))
    alex = {"Authorization": "Bearer " + users["alex"]}
    sam = {"Authorization": "Bearer " + users["sam"]}
    engine = create_database_engine(migrated_url)
    factory = sessionmaker(engine)
    try:
        with TestClient(create_app(settings)) as browser:
            assert browser.get(url).status_code == 401
            assert (
                browser.get(url, headers={"Authorization": "Bearer wrong"}).status_code
                == 401
            )
            body = {
                "title": "Sort keys",
                "recipe": "format-json",
                "source": '{"b":2,"a":1}',
            }
            assert (
                browser.post(
                    url, headers=alex, json={**body, "owner": "sam"}
                ).status_code
                == 422
            )
            assert (
                browser.post(
                    url, headers=alex, json={**body, "recipe": "sh"}
                ).status_code
                == 422
            )
            created = browser.post(url, headers=alex, json=body)
            assert created.status_code == 201
            target = url + "/" + created.json()["id"]
            assert browser.get(target, headers=sam).status_code == 404
            assert browser.get(target + "/events", headers=sam).status_code == 404
            assert browser.post(target + "/cancel", headers=sam).status_code == 404
            assert browser.get(url, headers=sam).json()["tasks"] == []
            assert asyncio.run(run_one(factory))
            result = browser.get(target, headers=alex)
            assert result.headers["cache-control"] == "no-store"
            assert result.json()["status"] == "passed"
            assert '+  "a": 1,' in result.json()["patch"]
            assert result.json()["checks"][0]["passed"]
            assert (
                "Worker started" in browser.get(target + "/events", headers=alex).text
            )
            assert browser.post(target + "/cancel", headers=alex).status_code == 409
            for payload, status in [
                ({**body, "source": "invalid"}, "failed"),
                ({"title": "Cancel me", "recipe": "sandbox-delay"}, "cancelled"),
            ]:
                item = browser.post(url, headers=alex, json=payload).json()
                link = url + "/" + item["id"]
                if status == "cancelled":
                    assert (
                        browser.post(link + "/cancel", headers=alex).status_code == 200
                    )
                    assert not asyncio.run(run_one(factory))
                else:
                    assert asyncio.run(run_one(factory))
                assert browser.get(link, headers=alex).json()["status"] == status
            assert browser.get(url, headers=alex).json()["counts"] == {
                "passed": 1,
                "failed": 1,
                "cancelled": 1,
            }
        monkeypatch.delenv("PRPRDK_CONTROL_USERS")
        with TestClient(create_app(settings)) as anonymous:
            assert (
                anonymous.get("/api/v1/tasks/" + created.json()["id"]).status_code
                == 404
            )
            assert anonymous.get(url).status_code == 503
    finally:
        engine.dispose()
