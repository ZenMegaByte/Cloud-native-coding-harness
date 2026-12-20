"""Authenticated control-plane routes. Ownership is always resolved server-side."""

import asyncio
import hmac
import json
import os
import re
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from prprdk_api.models import ControlRun, Task
from prprdk_api.tasks import TaskCreate, TaskResponse, TaskSession, enqueue

router = APIRouter(prefix="/api/v1/control", tags=["control"])
ACTIVE = {"pending", "running", "cancelling"}


def users_from_env() -> dict[str, str]:
    try:
        users = json.loads(os.environ.get("PRPRDK_CONTROL_USERS", "{}"))
        if (
            not isinstance(users, dict)
            or any(
                not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name)
                or not isinstance(key, str)
                or not re.fullmatch(r"[a-f0-9]{64}", key)
                for name, key in users.items()
            )
            or len(set(users.values())) != len(users)
        ):
            raise ValueError
        return users
    except ValueError:
        raise RuntimeError("Invalid PRPRDK_CONTROL_USERS configuration") from None


def authenticate(request: Request, authorization: str = Header("")) -> str:
    users = request.app.state.control_users
    if not users:
        raise HTTPException(503, "Control access is not configured")
    for name, key in users.items():
        if hmac.compare_digest(authorization.encode(), f"Bearer {key}".encode()):
            return name
    raise HTTPException(
        401, "Access key required", headers={"WWW-Authenticate": "Bearer"}
    )


Owner = Annotated[str, Depends(authenticate)]


class Submission(TaskCreate):
    recipe: Literal["format-json", "sandbox-id", "sandbox-delay"]
    source: str = Field(default="", max_length=8192)

    @model_validator(mode="after")
    def validate_input(self):
        if "\0" in self.source or (self.recipe == "format-json") != bool(
            self.source.strip()
        ):
            raise ValueError("Supply input only for the JSON formatter")
        return self


def event(message: str, stream: str = "system") -> dict[str, str]:
    return {"at": datetime.now(UTC).isoformat(), "stream": stream, "message": message}


def owned(session: Session, owner: str, task_id: UUID, *, lock: bool = False):
    query = (
        select(Task, ControlRun)
        .join(ControlRun)
        .where(Task.id == task_id, ControlRun.owner == owner)
    )
    row = session.execute(query.with_for_update() if lock else query).one_or_none()
    if row is None:
        raise HTTPException(404, "Task not found")
    return row


def summary(task: Task, recipe: str) -> dict:
    return {**TaskResponse.model_validate(task).model_dump(), "recipe": recipe}


@router.get("/tasks")
def overview(owner: Owner, session: TaskSession):
    query = (
        select(Task, ControlRun.recipe)
        .join(ControlRun)
        .where(ControlRun.owner == owner)
    )
    rows = session.execute(query.order_by(Task.created_at.desc(), Task.id).limit(100))
    counts = session.execute(
        select(Task.status, func.count())
        .join(ControlRun)
        .where(ControlRun.owner == owner)
        .group_by(Task.status)
    )
    return {
        "owner": owner,
        "counts": dict(counts.all()),
        "tasks": [summary(*row) for row in rows],
    }


@router.post("/tasks", status_code=201)
def submit(payload: Submission, owner: Owner, session: TaskSession):
    task = enqueue(payload, session)
    session.add(
        ControlRun(
            task_id=task.id,
            owner=owner,
            recipe=payload.recipe,
            source=payload.source,
            events=[event("Task queued")],
        )
    )
    result = summary(task, payload.recipe)
    session.commit()
    return result


@router.get("/tasks/{task_id}")
def detail(task_id: UUID, owner: Owner, session: TaskSession):
    task, run = owned(session, owner, task_id)
    return {
        **summary(task, run.recipe),
        "events": run.events,
        "patch": run.patch,
        "checks": run.checks,
    }


@router.post("/tasks/{task_id}/cancel")
def cancel(task_id: UUID, owner: Owner, session: TaskSession):
    task, run = owned(session, owner, task_id, lock=True)
    if task.status not in ACTIVE:
        raise HTTPException(409, "Task already finished")
    if task.status != "cancelling":
        task.status = "cancelled" if task.status == "pending" else "cancelling"
        run.events = [
            *run.events,
            event(
                "Cancelled" if task.status == "cancelled" else "Cancellation requested"
            ),
        ]
    result = summary(task, run.recipe)
    session.commit()
    return result


@router.get("/tasks/{task_id}/events")
def stream(task_id: UUID, owner: Owner, session: TaskSession, request: Request):
    owned(session, owner, task_id)
    factory = request.app.state.session_factory

    def read():
        # Never hold a database connection while waiting for network I/O.
        with factory() as connection:
            task, run = owned(connection, owner, task_id)
            return task.status, run.events

    async def frames():
        cursor = 0
        previous = None
        while True:
            status, events = await asyncio.to_thread(read)
            if previous != status or cursor < len(events):
                data = json.dumps({"status": status, "events": events[cursor:]})
                yield f"data: {data}\n\n"
                cursor, previous = len(events), status
            if status not in ACTIVE:
                return
            await asyncio.sleep(0.4)

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
