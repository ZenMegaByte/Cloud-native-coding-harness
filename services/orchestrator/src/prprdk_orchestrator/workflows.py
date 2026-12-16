from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

from prprdk_orchestrator.models import PREPARE_ACTIVITY, TaskPreparation, TaskRequest


@workflow.defn
class PrepareTaskWorkflow:
    @workflow.run
    async def run(self, request: TaskRequest) -> TaskPreparation:
        return await workflow.execute_activity(
            PREPARE_ACTIVITY,
            request.task_id,
            task_queue=request.activity_queue,
            result_type=TaskPreparation,
            start_to_close_timeout=timedelta(seconds=15),
            schedule_to_close_timeout=timedelta(minutes=5),
            heartbeat_timeout=timedelta(seconds=5),
            retry_policy=RetryPolicy(
                maximum_attempts=3, maximum_interval=timedelta(seconds=10)
            ),
            cancellation_type=workflow.ActivityCancellationType.WAIT_CANCELLATION_COMPLETED,
        )
