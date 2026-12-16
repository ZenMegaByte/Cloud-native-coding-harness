import json
import os
import secrets
import subprocess
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import grpc
import pytest

from prprdk_executor.v1.executor_pb2 import ExecuteRequest
from prprdk_executor.v1.executor_pb2_grpc import ExecutorStub
from prprdk_orchestrator.sandbox import execute

pytestmark = [
    pytest.mark.sandbox,
    pytest.mark.skipif(
        not os.getenv("PRPRDK_TEST_DOCKER"), reason="Requires a dedicated Docker engine"
    ),
]


def docker(*arguments: str) -> str:
    return subprocess.check_output(
        ["docker", *arguments], text=True, timeout=10
    ).strip()


def containers() -> set[str]:
    return set(
        docker(
            "ps", "-aq", "--filter", "label=io.prprdk.sandbox=managed-v1"
        ).splitlines()
    )


def wait_for(predicate, seconds: float = 10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if result := predicate():
            return result
        time.sleep(0.05)
    pytest.fail("Timed out waiting for the sandbox state")


@pytest.fixture(scope="module")
def executor() -> Iterator[tuple[str, str]]:
    expired = f"prprdk-sandbox-{uuid4()}"
    dock_id = docker(
        "create",
        "--name",
        expired,
        "--label",
        "io.prprdk.sandbox=managed-v1",
        "--label",
        "io.prprdk.sandbox.expires=1",
        "busybox:1.37.0",
        "true",
    )
    token = secrets.token_hex(32)
    binary = Path(__file__).resolve().parents[3] / "target/debug/prprdk-executor"
    with (
        tempfile.TemporaryFile(mode="w+t") as logs,
        subprocess.Popen(
            [binary],
            env={
                **os.environ,
                "PRPRDK_EXECUTOR_LOG_LEVEL": "info",
                "PRPRDK_EXECUTOR_HEALTH_ADDR": "127.0.0.1:0",
                "PRPRDK_EXECUTOR_GRPC_ADDR": "127.0.0.1:0",
                "PRPRDK_EXECUTOR_GRPC_TOKEN": token,
            },
            stderr=logs,
        ) as process,
    ):

        def ready():
            logs.seek(0)
            lines = logs.readlines()
            if process.poll() is not None:
                pytest.fail(f"Executor failed to start: {''.join(lines)}")
            for line in lines:
                if line.endswith("\n"):
                    fields = json.loads(line)["fields"]
                    if fields.get("event") == "executor.grpc_ready":
                        return fields["grpc_addr"]
            return None

        try:
            address = wait_for(ready, 20)
            wait_for(lambda: dock_id not in containers())
            yield address, token
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
                    pytest.fail("Executor failed to shut down")
            if dock_id in containers():
                docker("rm", "-f", dock_id)


def collect(address: str, token: str, argv: list[str], seconds: int = 0):
    events = list(execute(address, token, argv, seconds))
    assert events[-1].WhichOneof("event") == "exit"
    return (
        b"".join(event.stdout for event in events),
        b"".join(event.stderr for event in events),
        events[-1].exit,
    )


def test_authentication_and_argv(executor: tuple[str, str]) -> None:
    address, token = executor
    with pytest.raises(grpc.RpcError) as error:
        list(execute(address, "0" * 64, ["echo", "unauthorized"]))
    assert error.value.code() == grpc.StatusCode.UNAUTHENTICATED
    with pytest.raises(grpc.RpcError) as error:
        list(execute(address, token, ["sh"]))
    assert error.value.code() == grpc.StatusCode.PERMISSION_DENIED
    output, errors, result = collect(address, token, ["echo", "literal; argument"])
    assert (output, errors, result.code) == (b"literal; argument\n", b"", 0)
    _, errors, result = collect(address, token, ["cat", "/missing-file"])
    assert errors and result.code != 0


def test_effective_container_controls(executor: tuple[str, str]) -> None:
    address, token = executor
    output, _, result = collect(
        address,
        token,
        [
            "cat",
            "/sys/fs/cgroup/memory.max",
            "/sys/fs/cgroup/memory.swap.max",
            "/sys/fs/cgroup/pids.max",
            "/sys/fs/cgroup/cpu.max",
            "/proc/self/status",
            "/proc/mounts",
            "/proc/net/dev",
        ],
    )
    assert result.code == 0
    memory, swap, pids, cpu, *details = output.decode().splitlines()
    quota, period = map(int, cpu.split())
    assert (int(memory), int(swap), int(pids), quota / period) == (
        64 * 1024 * 1024,
        0,
        32,
        0.5,
    )
    assert any(
        line.split() == ["Uid:", "65534", "65534", "65534", "65534"] for line in details
    )
    assert any(line.split() == ["NoNewPrivs:", "1"] for line in details)
    assert any(line.split() == ["Seccomp:", "2"] for line in details)
    assert any(line.split() == ["CapEff:", "0000000000000000"] for line in details)
    assert "ro" in next(
        line.split()[3].split(",") for line in details if line.split()[1:2] == ["/"]
    )
    assert {
        line.split(":")[0].strip()
        for line in details
        if ":" in line and len(line.split()) == 17
    } >= {"lo"}
    assert not any(line.lstrip().startswith("eth0:") for line in details)


def test_timeout_and_disconnection_remove_containers(executor: tuple[str, str]) -> None:
    address, token = executor
    existing = containers()
    _, _, result = collect(address, token, ["sleep", "10"], 2)
    assert result.timed_out and result.code == 124
    assert containers() == existing

    with grpc.insecure_channel(address) as channel:
        call = ExecutorStub(channel).Execute(
            ExecuteRequest(argv=["sleep", "10"]),
            metadata=(("authorization", f"Bearer {token}"),),
            timeout=15,
        )
        started = wait_for(lambda: containers() - existing)
        assert call.cancel()
        wait_for(lambda: not (containers() & started))


def test_excess_output_stops_and_removes_container(executor: tuple[str, str]) -> None:
    address, token = executor
    existing = containers()
    with pytest.raises(grpc.RpcError) as error:
        list(execute(address, token, ["cat", "/dev/zero"], 5))
    assert error.value.code() == grpc.StatusCode.RESOURCE_EXHAUSTED
    assert containers() == existing
