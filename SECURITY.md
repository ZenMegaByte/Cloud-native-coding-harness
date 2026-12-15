# PRPRDK Security Policy

## Security status

Early development.
The platform is not approved for hostile public workloads.

## Threat model

Potential threats include:

- Malicious repository code.
- Prompt injection through repository content.
- Sandbox escape.
- Credential theft.
- Cross-tenant data access.
- Unauthorized execution.
- Resource exhaustion.
- Dependency supply-chain attacks.
- Cloud metadata access.
- Unbounded model API spending.

## Execution security

- Never execute untrusted code directly on the host.
- Run sandbox processes as non-root.
- Enforce CPU, memory, PID and execution time limits.
- Restrict writable directories.
- Restrict network access.
- Disable unnecessary Linux capabilities.
- Use appropriate seccomp and OS security policies.
- Never expose the Docker socket to untrusted workloads.
- Automatically clean up expired execution environments.

The Rust executor is a privileged infrastructure component.
Its API must be authenticated, authorized and restricted.

Docker and Kubernetes namespaces alone must not be treated
as sufficient hostile multi-tenant isolation.

## Agent security

- Treat repository content as untrusted input.
- Validate every model-generated tool request.
- Enforce authorized filesystem boundaries.
- Prevent unrestricted host command execution.
- Enforce token, tool-call and execution budgets.
- Require approval for destructive or external actions.

## Credentials

Never commit:
- API keys.
- Cloud credentials.
- Database passwords.
- Private keys.
- Authentication tokens.
- Real .env files.

Use local environment configuration and cloud secret managers.
Do not expose credentials in terminal logs or telemetry.

## Data isolation

Every task, execution, workspace and artifact must have
explicit ownership.

Validate access on the backend.

## Cloud security

Use least-privilege IAM, workload identities, restricted
networking and authenticated service communication.

Cloud metadata credentials must not be reachable by
untrusted execution environments.

## Security testing

Validate:
- Filesystem isolation.
- Authorization.
- Network restrictions.
- Resource enforcement.
- Secret handling.
- Cleanup.
- Cancellation.
- Prompt-injection resistance.

## Vulnerability reporting

Report suspected vulnerabilities privately to the project
owner. Do not publish credentials or exploit details in
public issues.

## Review requirements

Security-sensitive changes require immediate human review.
Never disable security controls merely to pass a test.
