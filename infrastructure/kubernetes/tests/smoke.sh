#!/usr/bin/env bash
# Smoke-test an idle, dedicated local release. No cluster credentials are printed.
set -euo pipefail
[[ "$(kubectl config current-context)" == kind-prprdk-m78 ]]
ns=prprdk-sandbox
identity=system:serviceaccount:prprdk:prprdk-executor
kubectl auth can-i create jobs.batch --as="$identity" -n "$ns" --quiet
for right in "get secrets" "create pods" "create rolebindings"; do
  read -r verb resource <<< "$right"
  [[ "$(kubectl auth can-i "$verb" "$resource" --as="$identity" -n "$ns")" == no ]]
done
[[ "$(kubectl auth can-i create jobs.batch --as="$identity" -n prprdk)" == no ]]
kubectl -n prprdk rollout status deployment/prprdk-worker --timeout=90s
worker() {
  kubectl -n prprdk exec deployment/prprdk-worker -c worker -- "$@"
}
worker python -c '
import os, socket
assert not os.path.exists("/var/run/secrets/kubernetes.io/serviceaccount/token")
socket.create_connection((os.environ["KUBERNETES_SERVICE_HOST"],443),3).close()
'
# Probe the very same endpoint from a restricted, temporary test pod.
probe=$(kubectl -n "$ns" create -f - -o name <<'YAML'
apiVersion: v1
kind: Pod
metadata:
  generateName: policy-probe-
spec:
  restartPolicy: Never
  activeDeadlineSeconds: 30
  automountServiceAccountToken: false
  securityContext:
    runAsNonRoot: true
    runAsUser: 65534
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: probe
      image: prprdk-control:m8
      imagePullPolicy: Never
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities: {drop: ["ALL"]}
      resources:
        limits: {memory: 64Mi, cpu: 500m, ephemeral-storage: 16Mi}
      command:
        - python
        - -c
        - |
          import os, socket, time
          from pathlib import Path
          assert not Path("/var/run/secrets/kubernetes.io/serviceaccount/token").exists()
          time.sleep(5)
          assert int(Path("/sys/fs/cgroup/memory.max").read_text()) <= 67108864
          try:
              socket.create_connection((os.environ["KUBERNETES_SERVICE_HOST"],443),3)
          except (TimeoutError,ConnectionRefusedError):
              print("Sandbox egress blocked")
          else:
              raise SystemExit("Unexpected network access")
YAML
)
trap 'kubectl -n "$ns" delete "$probe" --ignore-not-found --wait=false' EXIT
# The kubelet applies podPidsLimit at the parent pod cgroup.
kubectl -n "$ns" wait --for=condition=Ready "$probe" --timeout=25s
uid=$(kubectl -n "$ns" get "$probe" -o jsonpath='{.metadata.uid}')
node=$(kubectl -n "$ns" get "$probe" -o jsonpath='{.spec.nodeName}')
[[ "$node" == prprdk-m78-control-plane ]]
limit=$(docker exec "$node" find /sys/fs/cgroup -path "*pod${uid//-/_}.slice/pids.max" -exec cat '{}' \;)
[[ "$limit" == 128 ]]
kubectl -n "$ns" wait --for=jsonpath='{.status.phase}'=Succeeded "$probe" --timeout=40s ||
  { kubectl -n "$ns" logs "$probe"; exit 1; }
kubectl -n "$ns" logs "$probe"
worker prprdk-sandbox --timeout 30 id | grep 'uid=65534'
worker prprdk-sandbox --timeout 30 echo '$(KUBERNETES_SERVICE_HOST)' |
  grep -Fx '$(KUBERNETES_SERVICE_HOST)'
result=0
worker prprdk-sandbox --timeout 3 sleep 15 || result=$?
[[ "$result" == 124 ]]
[[ -z "$(kubectl -n "$ns" get jobs -o name)" ]]
echo "Executor isolation, literal arguments, timeout and cleanup passed."
