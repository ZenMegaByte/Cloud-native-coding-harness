from uuid import UUID

from temporalio.client import Client, WorkflowHandle
from temporalio.common import WorkflowIDConflictPolicy, WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError

from prprdk_orchestrator.config import Settings
from prprdk_orchestrator.models import TaskPreparation, TaskRequest
from prprdk_orchestrator.workflows import PrepareTaskWorkflow


def workflow_id(task_id: UUID) -> str:
    return f"prprdk-task-{task_id}"


async def submit_task(
    client: Client, settings: Settings, task_id: UUID
) -> WorkflowHandle[PrepareTaskWorkflow, TaskPreparation]:
    identifier = workflow_id(task_id)
    try:
        return await client.start_workflow(
            PrepareTaskWorkflow.run,
            TaskRequest(str(task_id), settings.activity_queue),
            id=identifier,
            task_queue=settings.workflow_queue,
            id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
        )
    except WorkflowAlreadyStartedError:
        return client.get_workflow_handle_for(PrepareTaskWorkflow.run, identifier)
