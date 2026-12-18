import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path

from prprdk_telemetry import open_telemetry
from pydantic import ValidationError

from prprdk_agent.contracts import MAX_MODEL_BYTES, Budget, Task
from prprdk_agent.providers import MockProvider, OllamaProvider, ProviderError
from prprdk_agent.runtime import AgentRuntime


def _bounded_read(path: Path) -> bytes:
    with path.open("rb") as file:
        content = file.read(MAX_MODEL_BYTES + 1)
    if len(content) > MAX_MODEL_BYTES:
        raise ValueError("Input exceeds the byte limit")
    return content


def main() -> int:
    parser = argparse.ArgumentParser(description="Produce a reviewed local Git patch")
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--task", required=True, type=Path)
    provider = parser.add_mutually_exclusive_group(required=True)
    provider.add_argument("--mock", type=Path)
    provider.add_argument("--ollama-model")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--calls", type=int, default=6)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--output-tokens", type=int, default=1024)
    arguments = parser.parse_args()
    try:
        task = Task.model_validate_json(_bounded_read(arguments.task))
        budget = Budget(
            attempts=arguments.attempts,
            calls=arguments.calls,
            seconds=arguments.seconds,
            output_tokens=arguments.output_tokens,
        )
        model = (
            MockProvider(_bounded_read(arguments.mock))
            if arguments.mock is not None
            else OllamaProvider(arguments.ollama_url, arguments.ollama_model)
        )
        with open_telemetry("prprdk-agent") as telemetry:
            result = asyncio.run(
                AgentRuntime(model, telemetry).run(arguments.repo, task, budget)
            )
    except ValidationError:
        print("agent: task, budget, or mock script failed validation", file=sys.stderr)
        return 2
    except (OSError, ProviderError, ValueError):
        print(
            "agent: could not read inputs or configure the local provider",
            file=sys.stderr,
        )
        return 2
    except KeyboardInterrupt:
        return 130

    report = asdict(result)
    report.pop("patch")
    print(json.dumps(report), file=sys.stderr)
    if result.outcome == "passed":
        sys.stdout.write(result.patch)
        return 0
    return 1
