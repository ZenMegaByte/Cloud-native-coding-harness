import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from uuid import UUID

from prprdk_telemetry import Telemetry, open_telemetry
from temporalio.client import Client, WorkflowFailureError
from temporalio.contrib.opentelemetry import TracingInterceptor
from temporalio.service import RPCError

from prprdk_orchestrator.client import submit_task, workflow_id
from prprdk_orchestrator.config import Settings
from prprdk_orchestrator.worker import run_workers
from prprdk_orchestrator.workflows import PrepareTaskWorkflow


def main() -> int:
    parser = argparse.ArgumentParser(description="Run or inspect PRPRDK task workflows")
    subcommands = parser.add_subparsers(dest="command", required=True)
    worker = subcommands.add_parser("worker")
    worker.add_argument(
        "--role", choices=("all", "workflow", "activity"), default="all"
    )
    for command in ("submit", "status", "result", "cancel"):
        subcommands.add_parser(command).add_argument("task_id", type=UUID)
    arguments = parser.parse_args()

    try:
        service = (
            f"prprdk-orchestrator-{arguments.role}"
            if arguments.command == "worker"
            else "prprdk-orchestrator-cli"
        )
        with open_telemetry(service) as telemetry:
            asyncio.run(run(arguments, Settings.from_env(), telemetry))
    except (
        ValueError,
        RuntimeError,
        WorkflowFailureError,
        RPCError,
        TimeoutError,
    ) as error:
        print(f"orchestrator: {error or type(error).__name__}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


async def run(
    arguments: argparse.Namespace, settings: Settings, telemetry: Telemetry
) -> None:
    interceptors = (
        (TracingInterceptor(tracer=telemetry.tracer),) if telemetry.enabled else ()
    )
    async with asyncio.timeout(10):
        client = await Client.connect(
            settings.address, namespace=settings.namespace, interceptors=interceptors
        )
    if arguments.command == "worker":
        await run_workers(client, settings, arguments.role)
        return

    with telemetry.tracer.start_as_current_span(
        "orchestrator.command",
        attributes={"command": arguments.command},
        record_exception=False,
    ) as span:
        async with asyncio.timeout(30):
            output = await run_command(arguments, client, settings)
        context = span.get_span_context()
        if arguments.command == "submit" and context.is_valid:
            output["trace_id"] = f"{context.trace_id:032x}"
    print(json.dumps(output))


async def run_command(
    arguments: argparse.Namespace, client: Client, settings: Settings
) -> dict:
    handle = client.get_workflow_handle_for(
        PrepareTaskWorkflow.run, workflow_id(arguments.task_id)
    )
    match arguments.command:
        case "submit":
            handle = await submit_task(client, settings, arguments.task_id)
            return {"workflow_id": handle.id}
        case "status":
            description = await handle.describe()
            return {"workflow_id": handle.id, "status": description.status.name}
        case "result":
            return asdict(await handle.result())
        case "cancel":
            await handle.cancel()
            return {"workflow_id": handle.id, "cancellation_requested": True}
        case _:
            raise ValueError("Unknown orchestrator command")
