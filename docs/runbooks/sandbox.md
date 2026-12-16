# Local Docker execution sandbox

Use a dedicated Linux Docker engine with default seccomp and working
memory, swap, CPU, and PID controls. Rootless Docker requires delegated
cgroup controllers to apply those limits. [Docker rootless resource limits](https://docs.docker.com/engine/security/rootless/tips/#limiting-resources)

Pull the approved image and opt the Rust daemon into serving gRPC.
Use the same generated token in the daemon and client environments.

```sh
docker pull busybox:1.37.0
export PRPRDK_EXECUTOR_GRPC_ADDR=127.0.0.1:50051
export PRPRDK_EXECUTOR_GRPC_TOKEN="$(openssl rand -hex 32)"
cargo run --locked --quiet -p prprdk-executor
```

```sh
uv run --project services/orchestrator --locked prprdk-sandbox -- echo hello
uv run --project services/orchestrator --locked prprdk-sandbox --timeout 2 -- sleep 10
```

The gRPC address must be loopback. The token grants access to the entire
local execution API. The approved executables are `echo`, `sleep`,
`true`, `false`, `id`, and `cat`. Arguments go directly to the
executable. Each run gets a fresh container with its network disabled,
a read-only root, a small temporary filesystem, a non-root UID, no
capabilities, and no host mounts. The executor resolves the approved
image to its local immutable ID before accepting requests.

Each executor admits four concurrent runs. The default deadline is 30
seconds, the maximum is 60, and the combined output limit is 1 MiB.
Output streams as separate stdout and stderr messages. A completed
call reports the process exit code. A timed-out call reports code 124
after container cleanup. A disconnected client cancels its run.
The container also applies its own deadline so losing the executor
process does not leave the command running indefinitely.

The executor removes containers after each run and periodically
reconciles expired containers carrying its ownership label and naming
convention. A restarted executor can clean up containers left behind
by a crash after their cleanup deadline.

Docker shares the host kernel. This configuration is for controlled
local workloads. A hostile multi-tenant deployment requires a stronger
isolation boundary, transport security, and per-user authorization.
See [the project security policy](../../SECURITY.md).

Run end-to-end tests against the dedicated engine.

```sh
PRPRDK_TEST_DOCKER=1 make test-sandbox
```

The source contract is
[`executor.proto`](../../contracts/protobuf/prprdk_executor/v1/executor.proto).
The Rust bindings are generated during the build. Run
`make executor-bindings` after editing the contract to update the Python
bindings using the locked generator.
