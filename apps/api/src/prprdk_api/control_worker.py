"""Drain bounded developer tasks. Run one independent process per worker slot."""

import asyncio
import difflib
import json
import os
import re
import signal
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from io import StringIO
from uuid import UUID

import grpc
from prprdk_executor.v1.executor_pb2 import ExecuteRequest
from prprdk_executor.v1.executor_pb2_grpc import ExecutorStub
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import sessionmaker

from prprdk_api.control import event
from prprdk_api.database import create_database_engine
from prprdk_api.models import ControlRun, Task

COMMANDS = {"sandbox-id": ["id"], "sandbox-delay": ["sleep", "15"]}


def checked_object(pairs: list[tuple]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate keys")
    return result


def format_json(source: str) -> str:
    """Return a patch without touching a workspace or executing submitted text."""
    original = json.loads(source, object_pairs_hook=checked_object)
    output = json.dumps(original, indent=2, sort_keys=True, allow_nan=False) + "\n"
    # Compare decimal values to catch silent float rounding or underflow.
    try:
        preserved = json.loads(source, parse_float=Decimal) == json.loads(
            output, parse_float=Decimal
        )
    except InvalidOperation:
        preserved = False
    if len(output) > 65536 or not preserved:
        raise ValueError("Cannot safely format this document")
    diff = difflib.unified_diff(
        list(StringIO(source)), list(StringIO(output)), "a/input.json", "b/input.json"
    )
    return "".join(
        line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
        for line in diff
    )


def claim(factory: sessionmaker):
    # A killed worker must not strand tasks or replay an ambiguous execution.
    expired = and_(
        Task.status.in_(["running", "cancelling"]),
        ControlRun.started_at < func.now() - timedelta(seconds=90),
    )
    with factory.begin() as session:
        row = session.execute(
            select(Task, ControlRun)
            .join(ControlRun)
            .where(or_(Task.status == "pending", expired))
            .order_by(Task.created_at, Task.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if row is None:
            return None
        task, run = row
        if task.status != "pending":
            task.status = "cancelled" if task.status == "cancelling" else "failed"
            run.events = [*run.events, event("Worker deadline expired")]
            return None
        task.status = "running"
        run.started_at = func.now()
        run.events = [*run.events, event("Worker started")]
        return task.id, run.recipe, run.source


def update(
    factory: sessionmaker,
    task_id: UUID,
    message: str | None = None,
    stream: str = "system",
    *,
    passed: bool | None = None,
    patch: str = "",
) -> bool:
    """Serialize progress and cancellation so a late result cannot win a race."""
    with factory.begin() as session:
        task, run = session.execute(
            select(Task, ControlRun)
            .join(ControlRun)
            .where(Task.id == task_id)
            .with_for_update()
        ).one()
        if task.status == "cancelling":
            task.status = "cancelled"
            run.events = [*run.events, event("Cancelled")]
            return False
        if task.status != "running":
            return False
        if message:
            run.events = [*run.events, event(message, stream)]
        if passed is not None:
            task.status = "passed" if passed else "failed"
            run.patch = patch
            run.checks = [{"name": message, "passed": passed}]
        return True


async def sandbox(factory: sessionmaker, task_id: UUID, recipe: str) -> None:
    token = os.getenv("PRPRDK_EXECUTOR_GRPC_TOKEN", "")
    address = os.getenv("PRPRDK_EXECUTOR_GRPC_ADDR", "127.0.0.1:50051")
    if not re.fullmatch("[a-fA-F0-9]{64}", token) or not re.fullmatch(
        r"127\.0\.0\.1:[0-9]{1,5}", address
    ):
        raise ValueError("Executor configuration invalid")
    argv = COMMANDS[recipe]
    if not update(factory, task_id, "$ " + " ".join(argv)):
        return
    async with grpc.aio.insecure_channel(address) as channel:
        call = ExecutorStub(channel).Execute(
            ExecuteRequest(argv=argv, timeout_seconds=45),
            metadata=(("authorization", f"Bearer {token}"),),
            timeout=55,
        )
        output = bytearray()
        chunks = 0
        try:
            while True:
                pending = asyncio.create_task(call.read())
                while not pending.done():
                    await asyncio.wait([pending], timeout=0.4)
                    if not update(factory, task_id):
                        call.cancel()
                        await asyncio.gather(pending, return_exceptions=True)
                        return
                item = pending.result()
                if item is grpc.aio.EOF:
                    raise ValueError("Missing exit")
                stream = item.WhichOneof("event")
                if stream == "exit":
                    ok = item.exit.code == 0 and not item.exit.timed_out
                    if recipe == "sandbox-id":
                        ok = ok and output.startswith(b"uid=65534")
                        check = "Sandbox runs as UID 65534"
                    else:
                        check = "15 second delay exits successfully"
                    update(factory, task_id, f"Exit {item.exit.code}")
                    update(factory, task_id, check, passed=ok)
                    return
                chunks += 1
                if stream not in {"stdout", "stderr"} or chunks > 32:
                    raise ValueError("Unexpected output")
                data = getattr(item, stream)
                output.extend(data)
                if len(output) > 16384:
                    raise ValueError("Output limit")
                if not update(factory, task_id, data.decode(errors="replace"), stream):
                    return
        finally:
            call.cancel()


async def run_one(factory: sessionmaker) -> bool:
    job = claim(factory)
    if not job:
        return False
    task_id, recipe, source = job
    if recipe == "format-json":
        if not update(factory, task_id, "Validating input.json and sorting keys"):
            return True
        try:
            patch = format_json(source)
        except (ValueError, RecursionError):
            update(
                factory,
                task_id,
                "Expected bounded JSON with unique keys and finite numbers",
                passed=False,
            )
        else:
            update(
                factory,
                task_id,
                "JSON parses and round-trips",
                passed=True,
                patch=patch,
            )
    else:
        try:
            await sandbox(factory, task_id, recipe)
        except (grpc.RpcError, ValueError, TimeoutError):
            update(
                factory,
                task_id,
                "Executor unavailable or invalid response",
                passed=False,
            )
    return True


async def main():
    engine = create_database_engine(os.environ["PRPRDK_DATABASE_URL"])
    factory = sessionmaker(engine)
    # On scale-down, finish the current bounded run before releasing the executor.
    stopping = asyncio.Event()
    loop = asyncio.get_running_loop()
    if hasattr(loop, "add_signal_handler") and os.name == "posix":
        loop.add_signal_handler(signal.SIGTERM, stopping.set)
    try:
        while not stopping.is_set():
            if not await run_one(factory):
                await asyncio.sleep(0.5)
    finally:
        engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
