from datetime import datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy.orm import Session

from prprdk_api.database import get_session
from prprdk_api.events import TaskCreatedV1
from prprdk_api.models import ControlRun, OutboxEvent, Task

router = APIRouter(prefix="/api/v1/tasks", tags=["tasks"])
TaskSession = Annotated[Session, Depends(get_session, scope="function")]


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]
    description: str | None = Field(default=None, max_length=5_000)

    @field_validator("title", "description")
    @classmethod
    def validate_text(cls, value: str | None) -> str | None:
        if value is not None and "\0" in value:
            raise ValueError("Text cannot contain null characters")
        return value


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    description: str | None
    status: str
    created_at: datetime


@router.post("", status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, session: TaskSession) -> TaskResponse:
    task = enqueue(payload, session)
    response = TaskResponse.model_validate(task)
    session.commit()
    return response


def enqueue(payload: TaskCreate, session: Session) -> Task:
    """Let the caller commit task, outbox entry and optional ownership together."""
    task = Task(title=payload.title, description=payload.description)
    session.add(task)
    session.flush()
    event = TaskCreatedV1(
        event_id=uuid4(),
        event_type="task.created",
        schema_version=1,
        occurred_at=task.created_at,
        task_id=task.id,
        status="pending",
    )
    session.add(
        OutboxEvent(
            event_id=event.event_id,
            task_id=event.task_id,
            occurred_at=event.occurred_at,
            payload=event.model_dump(mode="json"),
        )
    )
    return task


@router.get("/{task_id}")
def get_task(task_id: UUID, session: TaskSession) -> TaskResponse:
    task = session.get(Task, task_id)
    if task is None or session.get(ControlRun, task_id) is not None:
        raise HTTPException(status_code=404, detail="Task not found")
    return TaskResponse.model_validate(task)
