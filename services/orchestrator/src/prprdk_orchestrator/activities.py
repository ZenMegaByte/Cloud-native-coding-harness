from uuid import UUID

from temporalio import activity
from temporalio.exceptions import ApplicationError

from prprdk_orchestrator.models import PREPARE_ACTIVITY, TaskPreparation


@activity.defn(name=PREPARE_ACTIVITY)
async def prepare_task(task_id: str) -> TaskPreparation:
    try:
        canonical_id = str(UUID(task_id))
    except ValueError:
        raise ApplicationError("Task ID must be a UUID", non_retryable=True) from None
    return TaskPreparation(task_id=canonical_id)
