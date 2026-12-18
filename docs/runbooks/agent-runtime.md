# Local coding agent

The runner reads explicitly allowed files from a pinned Git commit. An
editor proposes complete replacements and a reviewer accepts or rejects
the candidate after deterministic checks. Feedback goes back to the editor
for a bounded number of attempts. A passing run writes a Git patch to
stdout and a JSON report to stderr.

## Try it with a scripted model

Run these commands from the PRPRDK repository root. The temporary Git
repository makes the demo independent of your current checkout.

```sh
demo=$(mktemp -d)
git init -q "$demo"
printf 'RETRIES = 1\n' > "$demo/service.py"
git -C "$demo" add service.py
git -C "$demo" -c user.name=Demo -c user.email=demo@example.invalid commit -qm baseline

cat > "$demo/task.json" <<'JSON'
{
  "instruction": "Increase the number of retries to three.",
  "files": ["service.py"],
  "checks": [
    {"path": "service.py", "kind": "python_syntax"},
    {"path": "service.py", "kind": "contains", "text": "RETRIES = 3"}
  ]
}
JSON
cat > "$demo/mock.json" <<'JSON'
[
  {"role": "editor", "response": {"edits": [{"path": "service.py", "content": "RETRIES =\n"}]}},
  {"role": "editor", "response": {"edits": [{"path": "service.py", "content": "RETRIES = 3\n"}]}},
  {"role": "reviewer", "response": {"approved": true, "feedback": ""}}
]
JSON

uv run --project packages/python/agent_runtime --locked prprdk-agent \
  --repo "$demo" --task "$demo/task.json" --mock "$demo/mock.json" > "$demo/fix.patch"
git -C "$demo" apply --check "$demo/fix.patch"
```

The first proposal fails the syntax check. The second proposal passes
both checks and is accepted by the reviewer. The report contains the
base commit, attempts, calls, token usage, and trace ID when telemetry is
enabled. Review the patch before applying it to your checkout.

## Local model and run limits

Use an already downloaded local model on a loopback Ollama instance.
Start Ollama with `OLLAMA_NO_CLOUD=1` for this setup. Replace
`LOCAL_MODEL` with the name of the local model. [Ollama Chat API](https://docs.ollama.com/api/chat)

```sh
uv run --project packages/python/agent_runtime --locked prprdk-agent \
  --repo "$demo" --task "$demo/task.json" --ollama-model LOCAL_MODEL \
  --ollama-url http://127.0.0.1:11434 --attempts 3 --calls 6 --seconds 60
```

- The default budget allows three attempts, six model calls, and 60
  seconds. `--output-tokens` limits Ollama generation per call.
- The committed snapshot is limited to eight regular UTF-8 text files,
  32 KiB per file, and 96 KiB total. Use repository-relative paths.
- Available checks are `contains`, `python_syntax`, and `json`.
  The runner compiles Python for syntax validation and parses JSON
  without evaluating repository code. The CLI produces patches for
  existing tracked files. Repository-specific test commands belong in
  a separately approved execution environment.
- The orchestration is local. The editor and reviewer share the selected
  provider and consume the same call budget. Tests use scripted replies
  and a loopback HTTP fixture for the Ollama adapter.

Use `make test-agent` to evaluate patch application, repair, budgets,
and path controls. See [the observability runbook](observability.md) to
trace a successful or failed run.
