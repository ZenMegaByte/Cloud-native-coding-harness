import asyncio
import signal
from datetime import timedelta
from typing import Literal

from temporalio.client import Client
from temporalio.worker import Worker

from prprdk_orchestrator.activities import prepare_task
from prprdk_orchestrator.config import Settings
from prprdk_orchestrator.workflows import PrepareTaskWorkflow

WorkerRole = Literal["all", "workflow", "activity"]


def workers_for(client: Client, settings: Settings, role: WorkerRole) -> list[Worker]:
    workers: list[Worker] = []
    if role in ("all", "workflow"):
        workers.append(
            Worker(
                client,
                task_queue=settings.workflow_queue,
                workflows=[PrepareTaskWorkflow],
                max_concurrent_workflow_tasks=settings.workflow_slots,
            )
        )
    if role in ("all", "activity"):
        workers.append(
            Worker(
                client,
                task_queue=settings.activity_queue,
                activities=[prepare_task],
                max_concurrent_activities=settings.activity_slots,
                graceful_shutdown_timeout=timedelta(seconds=10),
            )
        )
    return workers


async def run_workers(client: Client, settings: Settings, role: WorkerRole) -> None:
    workers = workers_for(client, settings, role)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    registered: list[signal.Signals] = []
    try:
        for kind in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(kind, stop.set)
            except NotImplementedError:
                break
            registered.append(kind)
        async with asyncio.TaskGroup() as group:
            for worker in workers:
                group.create_task(worker.run())
            await stop.wait()
            await asyncio.gather(*(worker.shutdown() for worker in workers))
    finally:
        for kind in registered:
            loop.remove_signal_handler(kind)
