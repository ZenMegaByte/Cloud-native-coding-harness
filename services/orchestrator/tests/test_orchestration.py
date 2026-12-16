import asyncio
import os
import sys
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio
from temporalio import activity
from temporalio.client import Client, WorkflowExecutionStatus, WorkflowFailureError
from temporalio.exceptions import CancelledError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from prprdk_orchestrator.activities import prepare_task
from prprdk_orchestrator.client import submit_task
from prprdk_orchestrator.config import Settings
from prprdk_orchestrator.models import PREPARE_ACTIVITY, TaskPreparation
from prprdk_orchestrator.worker import workers_for

pytestmark = pytest.mark.asyncio(loop_scope="module")


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def temporal() -> AsyncIterator[Client]:
    async with await WorkflowEnvironment.start_local(
        dev_server_existing_path=os.getenv("PRPRDK_TEST_TEMPORAL_CLI"),
        dev_server_startup_timeout=timedelta(seconds=20),
    ) as environment:
        yield environment.client


@pytest.fixture
def settings() -> Settings:
    return Settings(queue_prefix=f"test-{uuid4().hex}", activity_slots=1)


async def test_concurrent_submission_and_closed_run_idempotency(
    temporal: Client, settings: Settings
) -> None:
    ids = [uuid4() for _ in range(3)]
    async with asyncio.timeout(20), AsyncExitStack() as stack:
        for worker in workers_for(temporal, settings, "all"):
            await stack.enter_async_context(worker)
        original, duplicate, *others = await asyncio.gather(
            *(submit_task(temporal, settings, task_id) for task_id in [ids[0], *ids])
        )
        assert original.result_run_id == duplicate.result_run_id
        results = await asyncio.gather(
            *(handle.result() for handle in [original, *others])
        )
        assert [result.task_id for result in results] == [
            str(task_id) for task_id in ids
        ]
        after_completion = await submit_task(temporal, settings, ids[0])
        assert (await after_completion.describe()).run_id == original.result_run_id


async def test_worker_slot_applies_backpressure_and_cancellation(
    temporal: Client, settings: Settings
) -> None:
    entered: asyncio.Queue[str] = asyncio.Queue()
    release = asyncio.Event()

    @activity.defn(name=PREPARE_ACTIVITY)
    async def throttled(task_id: str) -> TaskPreparation:
        entered.put_nowait(task_id)
        while not release.is_set():
            activity.heartbeat()
            await asyncio.sleep(0.05)
        return await prepare_task(task_id)

    task_ids = [uuid4(), uuid4()]
    async with asyncio.timeout(20), AsyncExitStack() as stack:
        for worker in workers_for(temporal, settings, "workflow"):
            await stack.enter_async_context(worker)
        await stack.enter_async_context(
            Worker(
                temporal,
                task_queue=settings.activity_queue,
                activities=[throttled],
                max_concurrent_activities=settings.activity_slots,
                default_heartbeat_throttle_interval=timedelta(milliseconds=100),
            )
        )
        handles = {
            str(task_id): await submit_task(temporal, settings, task_id)
            for task_id in task_ids
        }
        first = await entered.get()
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(entered.get(), timeout=0.4)
        await handles[first].cancel()
        with pytest.raises(WorkflowFailureError) as failure:
            await handles[first].result()
        assert isinstance(failure.value.cause, CancelledError)
        assert (
            await handles[first].describe()
        ).status == WorkflowExecutionStatus.CANCELED
        second = await entered.get()
        assert second != first
        release.set()
        assert (await handles[second].result()).task_id == second


async def test_activity_recovers_after_worker_process_crashes(
    temporal: Client, settings: Settings
) -> None:
    attempts: list[int] = []

    @activity.defn(name=PREPARE_ACTIVITY)
    async def replacement(task_id: str) -> TaskPreparation:
        attempts.append(activity.info().attempt)
        return await prepare_task(task_id)

    crashed_worker = await asyncio.create_subprocess_exec(
        sys.executable,
        str(Path(__file__).with_name("crash_worker.py")),
        env={
            **os.environ,
            "PRPRDK_TEMPORAL_ADDRESS": temporal.service_client.config.target_host,
            "PRPRDK_TEMPORAL_NAMESPACE": temporal.namespace,
            "PRPRDK_TEMPORAL_QUEUE_PREFIX": settings.queue_prefix,
        },
    )
    try:
        async with asyncio.timeout(25), AsyncExitStack() as stack:
            for worker in workers_for(temporal, settings, "workflow"):
                await stack.enter_async_context(worker)
            task_id = uuid4()
            handle = await submit_task(temporal, settings, task_id)
            assert await crashed_worker.wait() == 73
            await stack.enter_async_context(
                Worker(
                    temporal,
                    task_queue=settings.activity_queue,
                    activities=[replacement],
                )
            )
            assert (await handle.result()).task_id == str(task_id)
            assert attempts == [2]
    finally:
        if crashed_worker.returncode is None:
            crashed_worker.kill()
            await crashed_worker.wait()
