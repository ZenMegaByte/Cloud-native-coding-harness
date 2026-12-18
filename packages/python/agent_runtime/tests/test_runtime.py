import asyncio
import json
import os
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from prprdk_telemetry import Telemetry
from pydantic import ValidationError

from prprdk_agent.contracts import Budget, Task
from prprdk_agent.providers import (
    Completion,
    MockProvider,
    OllamaProvider,
    ProviderError,
)
from prprdk_agent.runtime import AgentRuntime


def git(root: Path, *args: str, stdin: str | None = None) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        input=stdin,
        text=True,
        check=True,
        capture_output=True,
        timeout=5,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull},
    ).stdout


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    git(tmp_path, "init", "--quiet")
    (tmp_path / "service.py").write_text("RETRIES = 1", encoding="utf-8")
    (tmp_path / "config.json").write_text('{"enabled": false}\n', encoding="utf-8")
    (tmp_path / "alias.py").symlink_to("service.py")
    git(tmp_path, "add", "--", ".")
    git(
        tmp_path,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-m",
        "Initial",
    )
    return tmp_path


def scripted(*replies: tuple[str, dict]) -> MockProvider:
    return MockProvider(
        json.dumps(
            [{"role": role, "response": response} for role, response in replies]
        ).encode()
    )


def edit(path: str, content: str) -> tuple[str, dict]:
    return "editor", {"edits": [{"path": path, "content": content}]}


def review(approved: bool = True) -> tuple[str, dict]:
    return "reviewer", {
        "approved": approved,
        "feedback": "Ask the editor to retain the requested value",
    }


def run(root: Path, task: Task, model: MockProvider, budget: Budget | None = None):
    return asyncio.run(AgentRuntime(model).run(root, task, budget or Budget()))


def python_task() -> Task:
    return Task(
        instruction="Increase retries to three",
        files=["service.py"],
        checks=[
            {"path": "service.py", "kind": "python_syntax"},
            {"path": "service.py", "kind": "contains", "text": "RETRIES = 3"},
        ],
    )


def test_repairs_python_and_delivers_a_git_applicable_patch(repository: Path) -> None:
    result = run(
        repository,
        python_task(),
        scripted(
            edit("service.py", "RETRIES = 3\nreturn 10\n"),
            edit("service.py", "RETRIES = 3\n"),
            review(),
        ),
    )
    assert (result.outcome, result.attempts, result.calls) == ("passed", 2, 3)
    assert (result.input_tokens, result.output_tokens, result.provider_cost_usd) == (
        0,
        0,
        0,
    )
    assert git(repository, "status", "--porcelain") == ""
    git(repository, "apply", "--check", "-", stdin=result.patch)
    git(repository, "apply", "-", stdin=result.patch)
    assert (repository / "service.py").read_text(encoding="utf-8") == "RETRIES = 3\n"


def test_updates_json_after_reviewer_requests_repair(repository: Path) -> None:
    task = Task(
        instruction="Enable the service",
        files=["config.json"],
        checks=[
            {"path": "config.json", "kind": "json"},
            {"path": "config.json", "kind": "contains", "text": '"enabled": true'},
        ],
    )
    candidate = edit("config.json", '{"enabled": true}\n')
    result = run(
        repository, task, scripted(candidate, review(False), candidate, review())
    )
    assert (result.outcome, result.attempts, result.calls) == ("passed", 2, 4)
    git(repository, "apply", "-", stdin=result.patch)
    assert json.loads((repository / "config.json").read_text()) == {"enabled": True}


def test_out_of_scope_edits_and_call_budget_produce_no_patch(repository: Path) -> None:
    denied = run(
        repository,
        python_task(),
        scripted(edit("config.json", "{}")),
        Budget(attempts=1),
    )
    assert denied.outcome == "attempts_exhausted" and not denied.patch
    limited = run(
        repository,
        python_task(),
        scripted(edit("service.py", "RETRIES = 3\n")),
        Budget(calls=1),
    )
    assert (limited.outcome, limited.calls, limited.patch) == ("calls_exhausted", 1, "")
    assert git(repository, "status", "--porcelain") == ""


def test_deadline_cancels_a_slow_provider(repository: Path) -> None:
    class SlowProvider:
        name = "test-local"

        async def complete(
            self,
            role: str,
            prompt: str,
            schema: dict,
            output_tokens: int,
            seconds: float,
        ) -> Completion:
            await asyncio.sleep(5)
            raise AssertionError("The runtime must cancel this call")

    result = asyncio.run(
        AgentRuntime(SlowProvider()).run(repository, python_task(), Budget(seconds=1))
    )
    assert (result.outcome, result.calls, result.patch) == ("deadline_exceeded", 1, "")
    assert result.input_tokens is None and result.output_tokens is None


def test_forbids_private_paths_and_tracked_symlinks(repository: Path) -> None:
    for path in (".env", "../service.py", ".SSH/id_rsa", "/service.py", "private.key"):
        with pytest.raises(ValidationError):
            Task(
                instruction="Read a file",
                files=[path],
                checks=[{"path": path, "kind": "json"}],
            )

    task = Task(
        instruction="Edit a file",
        files=["alias.py"],
        checks=[{"path": "alias.py", "kind": "python_syntax"}],
    )
    result = run(repository, task, scripted())
    assert (result.outcome, result.calls, result.patch) == ("failed", 0, "")
    assert "regular files" in result.message


def test_run_trace_and_metrics_exclude_task_content(repository: Path) -> None:
    task = python_task().model_copy(update={"instruction": "PRIVATE-TASK-CONTENT"})
    trace_exporter = InMemorySpanExporter()
    traces = TracerProvider()
    traces.add_span_processor(SimpleSpanProcessor(trace_exporter))
    reader = InMemoryMetricReader()
    meters = MeterProvider(metric_readers=[reader])
    try:
        telemetry = Telemetry(traces.get_tracer("test"), meters.get_meter("test"))
        model = scripted(edit("service.py", "RETRIES = 3\n"), review())
        result = asyncio.run(
            AgentRuntime(model, telemetry).run(repository, task, Budget())
        )
        spans = trace_exporter.get_finished_spans()
        assert {span.name for span in spans} == {
            "agent.run",
            "agent.repository.read",
            "agent.provider.complete",
            "agent.checks",
        }
        assert {f"{span.context.trace_id:032x}" for span in spans} == {result.trace_id}
        assert all("PRIVATE-TASK-CONTENT" not in span.to_json() for span in spans)
        assert all("RETRIES" not in span.to_json() for span in spans)
        metrics = reader.get_metrics_data()
        assert metrics is not None
        values = {
            metric.name: sum(point.value for point in metric.data.data_points)
            for resource in metrics.resource_metrics
            for scope in resource.scope_metrics
            for metric in scope.metrics
            if metric.name
            in {
                "prprdk.agent.runs",
                "prprdk.agent.provider.calls",
                "prprdk.agent.provider.cost_usd",
            }
        }
        assert values == {
            "prprdk.agent.runs": 1,
            "prprdk.agent.provider.calls": 2,
            "prprdk.agent.provider.cost_usd": 0,
        }
    finally:
        meters.shutdown()
        traces.shutdown()


def test_provider_rejects_non_loopback_targets() -> None:
    for address in (
        "https://127.0.0.1:11434",
        "http://192.0.2.1:11434",
        "http://127.0.0.1:11434/api",
    ):
        with pytest.raises(ProviderError):
            OllamaProvider(address, "local-model")


def test_local_provider_uses_structured_requests_and_reports_token_counts() -> None:
    requests: list[dict] = []

    class LocalModel(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            assert self.path == "/api/chat"
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(payload)
            content = json.dumps({"approved": True, "feedback": ""})
            body = json.dumps(
                {
                    "message": {"content": content},
                    "prompt_eval_count": 31,
                    "eval_count": 9,
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args) -> None:
            return

    with ThreadingHTTPServer(("127.0.0.1", 0), LocalModel) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            provider = OllamaProvider(
                f"http://127.0.0.1:{server.server_port}", "local-test"
            )
            result = asyncio.run(
                provider.complete("reviewer", "test", {"type": "object"}, 128, 5)
            )
        finally:
            server.shutdown()
            thread.join(timeout=5)
    assert requests[0]["stream"] is False
    assert requests[0]["format"] == {"type": "object"}
    assert requests[0]["options"]["num_predict"] == 128
    assert (result.input_tokens, result.output_tokens) == (31, 9)
