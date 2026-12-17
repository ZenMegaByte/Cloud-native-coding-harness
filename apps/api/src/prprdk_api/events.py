from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class TaskCreatedV1(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    event_id: UUID
    event_type: Literal["task.created"]
    schema_version: Annotated[int, Field(ge=1, le=1)]
    occurred_at: AwareDatetime
    task_id: UUID
    status: Literal["pending"]
