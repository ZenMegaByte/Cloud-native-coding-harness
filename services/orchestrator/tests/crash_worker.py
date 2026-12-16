"""Run an activity worker that exits abruptly after receiving its first task."""

import asyncio
import os

from temporalio import activity
from temporalio.client import Client
from temporalio.worker import Worker

from prprdk_orchestrator.config import Settings
from prprdk_orchestrator.models import PREPARE_ACTIVITY


@activity.defn(name=PREPARE_ACTIVITY)
async def crash(_task_id: str) -> None:
    os._exit(73)


async def run() -> None:
    settings = Settings.from_env()
    client = await Client.connect(settings.address, namespace=settings.namespace)
    await Worker(client, task_queue=settings.activity_queue, activities=[crash]).run()


if __name__ == "__main__":
    asyncio.run(run())
