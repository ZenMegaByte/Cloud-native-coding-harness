# Known Issues and Limitations

## Confirmed defects

No implementation defects recorded yet.
No application functionality has been validated.

## Outstanding validation

| ID | Issue | Status |
|---|---|---|
| KI-001 | WSL development tooling not verified | Open |
| KI-002 | Docker connectivity not verified | Open |
| KI-003 | Python dependency setup not validated | Open |
| KI-004 | Cross-platform setup not validated | Open |
| KI-005 | Git branch state not verified | Open |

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
