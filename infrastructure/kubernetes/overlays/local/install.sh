#!/usr/bin/env bash
# Provision only a dedicated local kind cluster. Never replace an existing Secret.
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ "$(kubectl config current-context)" != "kind-prprdk-m78" ]]; then
  echo "Select the dedicated kind-prprdk-m78 cluster first." >&2
  exit 1
fi
for ns in prprdk prprdk-sandbox; do
  kubectl create namespace "$ns" --dry-run=client -o yaml | kubectl apply -f -
done
kubectl label namespace prprdk-sandbox pod-security.kubernetes.io/enforce=restricted --overwrite
if ! kubectl -n prprdk get secret prprdk-local >/dev/null 2>&1; then
  : "${PRPRDK_TEST_KEY:?Set a private developer key before first install}"
  [[ "$PRPRDK_TEST_KEY" =~ ^[a-f0-9]{64}$ ]] || exit 1
  app_password=$(openssl rand -hex 32)
  {
    printf 'users={"developer":"%s"}\n' "$PRPRDK_TEST_KEY"
    printf 'grpc-token=%s\n' "$(openssl rand -hex 32)"
    printf 'postgres-password=%s\n' "$(openssl rand -hex 32)"
    printf 'app-password=%s\n' "$app_password"
    printf 'database-url=postgresql+psycopg://harness:%s@prprdk-db:5432/prprdk\n' "$app_password"
  } | kubectl -n prprdk create secret generic prprdk-local --from-env-file=/dev/stdin
fi
endpoint=$(kubectl -n default get endpointslices -l kubernetes.io/service-name=kubernetes -o jsonpath='{.items[0].endpoints[0].addresses[0]}')
service=$(kubectl -n default get service kubernetes -o jsonpath='{.spec.clusterIP}')
helm upgrade --install prprdk helm/prprdk -n prprdk \
  --set-string apiEndpoint="$endpoint" --set-string apiService="$service" \
  --wait --timeout 4m
