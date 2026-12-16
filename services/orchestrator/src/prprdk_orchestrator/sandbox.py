import argparse
import ipaddress
import os
import sys
from collections.abc import Iterator

import grpc

from prprdk_executor.v1.executor_pb2 import ExecuteEvent, ExecuteRequest
from prprdk_executor.v1.executor_pb2_grpc import ExecutorStub


def execute(
    address: str, token: str, argv: list[str], seconds: int = 0
) -> Iterator[ExecuteEvent]:
    try:
        host, port = address.rsplit(":", 1)
        valid_address = (
            ipaddress.ip_address(host.strip("[]")).is_loopback
            and 1 <= int(port) <= 65535
        )
    except ValueError:
        valid_address = False
    if not valid_address:
        raise ValueError("Executor must use a loopback IP address and port")

    with grpc.insecure_channel(address) as channel:
        yield from ExecutorStub(channel).Execute(
            ExecuteRequest(argv=argv, timeout_seconds=seconds),
            metadata=(("authorization", f"Bearer {token}"),),
            timeout=(seconds or 30) + 10,
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run an approved command in a local sandbox"
    )
    parser.add_argument(
        "--timeout", type=int, default=0, choices=range(61), metavar="0–60"
    )
    parser.add_argument("argv", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    argv = options.argv[1:] if options.argv[:1] == ["--"] else options.argv
    if not argv:
        parser.error("an executable is required")
    token = os.getenv("PRPRDK_EXECUTOR_GRPC_TOKEN", "")
    if not token:
        parser.error("set PRPRDK_EXECUTOR_GRPC_TOKEN")
    address = os.getenv("PRPRDK_EXECUTOR_GRPC_ADDR", "127.0.0.1:50051")
    try:
        for event in execute(address, token, argv, options.timeout):
            match event.WhichOneof("event"):
                case "stdout":
                    sys.stdout.buffer.write(event.stdout)
                    sys.stdout.buffer.flush()
                case "stderr":
                    sys.stderr.buffer.write(event.stderr)
                    sys.stderr.buffer.flush()
                case "exit":
                    return event.exit.code
    except grpc.RpcError as error:
        print(f"sandbox: {error.code().name}: {error.details()}", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"sandbox: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    print("sandbox: executor stream closed before reporting an exit", file=sys.stderr)
    return 1
