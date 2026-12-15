# Known Issues and Limitations

## Confirmed defects

No implementation defects recorded yet.

## Outstanding validation

| ID | Issue | Status |
|---|---|---|
| KI-001 | WSL development tooling | Verified |
| KI-002 | Default Docker socket denies access in WSL. Compose was verified with a temporary rootless engine. | Open |
| KI-003 | Locked Python dependency setup | Verified |
| KI-004 | Cross-platform setup not validated | Open |
| KI-005 | Git branch state | Verified |
| KI-006 | First hosted CI run pending | Open |

## Architectural limitations

- Docker alone is insufficient for hostile multi-tenant execution.
- Firecracker requires compatible Linux/KVM infrastructure.
- Local hardware may not support 100 active sandboxes.
- Cloud costs and regional capabilities are not yet evaluated.
- Rust performance advantages have not been benchmarked.
- Model quality and token consumption remain unmeasured.
- Multi-cloud portability has not been demonstrated.

## Issue recording format

ID:
Description:
Affected component:
Severity:
Reproduction steps:
Expected behavior:
Actual behavior:
Workaround:
Proposed resolution:
Status:

Never close an issue without appropriate verification.
