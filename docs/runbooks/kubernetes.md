# Local Kubernetes

Use a dedicated, disposable kind cluster. Verified on WSL2 with a
rootless Linux Docker engine, kind 0.33, Kubernetes 1.37, kubectl 1.37,
Helm 4, cgroup v2, kindnet network policy enforcement and local-path
storage. The scripts target one IPv4 control-plane node. They build
images locally and make no cloud or model calls.

## Deploy

Run from the repository root. Start with a working Docker context, Git,
Bash, OpenSSL, Rust, Node, npm, Helm, kind and kubectl. Use a fresh
kubeconfig so the commands leave your regular context alone. Keep this
shell for the verification steps.

```sh
export KUBECONFIG="$(mktemp -d)/config"
export PRPRDK_TEST_KEY="$(openssl rand -hex 32)"
local_dir=infrastructure/kubernetes/overlays/local
kind create cluster --name prprdk-m78 --config "$local_dir/kind.yaml" --wait 2m
make k8s-build
bash "$local_dir/load.sh"
bash "$local_dir/install.sh"
kubectl -n prprdk get pods,pvc
kubectl -n prprdk port-forward service/prprdk-api 8000:8000
```

Open http://127.0.0.1:8000. Use the generated key privately as the
developer access key. The installer sends secrets on stdin and reuses
the existing Secret on upgrade. Keep the original key. Replacing it
locally has no effect on an installed release. The database password
must stay paired with the persistent volume.

The loader exports native-platform images so kind does not require
layers for unused architectures. Images use local tags with pull policy
Never. After a rebuild, reload the images and restart the affected
Deployment. Tag changes or Helm template changes trigger a new rollout.
Use a fresh cluster to change the kubelet's pod PID limit.

## Verify

In a second shell with the same private kubeconfig, Docker context and
developer key, run the following checks. Keep the sandbox queue idle
during the isolation test. The browser test requires a Chromium binary
or Playwright Chromium and leaves example rows in the database.

```sh
make k8s-check
bash infrastructure/kubernetes/tests/smoke.sh
npm --prefix apps/frontend ci --ignore-scripts --no-audit
export CHROMIUM_PATH="$(command -v chromium)"
make web-test
```

The smoke test checks RBAC, compares API connectivity from a worker
and a restricted probe, and reads the parent pod PID cgroup on the kind
node. It also checks the memory ceiling, missing token mount, actual UID,
literal arguments, timeout and Job deletion. Verify that the probe fails
closed on a different CNI before running workloads there.

Scale the task workers independently of the web server. For example,
start two delay tasks and watch both Jobs enter Running before lowering
the replica count. Both tasks should finish. The next Helm upgrade
restores the configured replica count (two by default).

```sh
kubectl -n prprdk-sandbox get jobs
kubectl -n prprdk scale deployment/prprdk-worker --replicas=1
kubectl -n prprdk scale deployment/prprdk-worker --replicas=2
kubectl -n prprdk rollout status deployment/prprdk-worker
```

## Boundaries and recovery

- The control namespace holds PostgreSQL with a PVC, an API that serves
  the built React app and runs migrations before startup, and Python
  workers. A worker waits for the schema. Its native Rust sidecar starts
  before Python and remains available while the worker drains on SIGTERM.
- Only the sidecar mounts the projected service account token. Its role
  can manage Jobs and read pods and logs in the dedicated sandbox
  namespace. Keep that namespace free of secrets and unrelated workloads.
  The worker and sidecar share networking and a loopback gRPC credential.
- The backend defaults to Docker outside the chart. Kubernetes runs the
  existing approved executables directly in BusyBox, without a shell or
  host mounts. Pod security admission enforces the restricted profile.
  Jobs use UID 65534, a read-only root filesystem, 0.5 CPU, 64 MiB memory,
  16 MiB ephemeral storage and a node limit of 128 PIDs per pod. The
  namespace quota bounds active pods at eight and Job objects at twelve.
  The kubelet log stream merges stdout and stderr. The executor forwards
  the merged bytes as stdout with a 1 MiB limit.
- Rust requests foreground deletion on completion or disconnect.
  A Job deadline and TTL provide fallback cleanup. Timeouts include
  scheduling. Check Jobs, namespace events and quota if a task fails.
  Pending tasks remain in PostgreSQL through worker restarts. The API
  health probe only checks HTTP availability.
- This deployment is for local developer tasks. No cloud access,
  public ingress, hostile tenant isolation or automatic scaling is
  configured. A manual Helm uninstall leaves the PVC, namespaces and
  bootstrap Secret. To discard this disposable cluster and its database
  after review, use `kind delete cluster --name prprdk-m78` only after
  confirming you no longer need the data.
