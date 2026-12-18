import asyncio
import json
import os
import sys
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from uuid import uuid4

import pytest
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
)
from temporalio.testing import WorkflowEnvironment


@pytest.fixture
def trace_receiver() -> Iterator[tuple[str, list[tuple[str, str, str]]]]:
    received: list[tuple[str, str, str]] = []

    class Receiver(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            data = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/v1/traces":
                request = ExportTraceServiceRequest.FromString(data)
                for resource in request.resource_spans:
                    service = next(
                        field.value.string_value
                        for field in resource.resource.attributes
                        if field.key == "service.name"
                    )
                    received.extend(
                        (service, span.trace_id.hex(), span.name)
                        for scope in resource.scope_spans
                        for span in scope.spans
                    )
            self.send_response(200)
            self.send_header("Content-Type", "application/x-protobuf")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_args) -> None:
            return

    with ThreadingHTTPServer(("127.0.0.1", 0), Receiver) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", received
        finally:
            server.shutdown()
            thread.join(timeout=5)


async def test_trace_correlates_cli_workflow_and_activity_processes(
    trace_receiver: tuple[str, list[tuple[str, str, str]]],
) -> None:
    endpoint, received = trace_receiver
    cli = Path(sys.executable).with_name("prprdk-orchestrator")
    workers: list[asyncio.subprocess.Process] = []
    async with await WorkflowEnvironment.start_local(
        dev_server_existing_path=os.getenv("PRPRDK_TEST_TEMPORAL_CLI")
    ) as environment:
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("OTEL_")
        }
        env.update(
            OTEL_EXPORTER_OTLP_ENDPOINT=endpoint,
            PRPRDK_TEMPORAL_ADDRESS=environment.client.service_client.config.target_host,
            PRPRDK_TEMPORAL_QUEUE_PREFIX=f"trace-test-{uuid4().hex}",
        )
        task_id = str(uuid4())

        async def command(operation: str) -> dict:
            process = await asyncio.create_subprocess_exec(
                cli,
                operation,
                task_id,
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(), 20)
                assert process.returncode == 0, stderr.decode()
                return json.loads(stdout)
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()

        try:
            for role in ("workflow", "activity"):
                workers.append(
                    await asyncio.create_subprocess_exec(
                        cli, "worker", "--role", role, env=env
                    )
                )
            submitted = await command("submit")
            assert await command("result") == {"task_id": task_id, "status": "prepared"}
        finally:
            for worker in workers:
                if worker.returncode is None:
                    worker.terminate()
            for worker in workers:
                try:
                    assert await asyncio.wait_for(worker.wait(), 20) == 0
                finally:
                    if worker.returncode is None:
                        worker.kill()
                        await worker.wait()

    correlated = {
        service: name
        for service, trace_id, name in received
        if trace_id == submitted["trace_id"]
        and (
            service.endswith("-cli") or name.startswith(("RunWorkflow", "RunActivity"))
        )
    }
    assert correlated.keys() == {
        "prprdk-orchestrator-cli",
        "prprdk-orchestrator-workflow",
        "prprdk-orchestrator-activity",
    }
