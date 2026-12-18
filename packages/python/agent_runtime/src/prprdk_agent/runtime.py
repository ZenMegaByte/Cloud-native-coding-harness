import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from pydantic import ValidationError

from prprdk_agent.contracts import MAX_MODEL_BYTES, Budget, Proposal, Review, Task
from prprdk_agent.providers import Completion, Provider, ProviderError, Role
from prprdk_agent.repository import RepositoryError, read_snapshot


@dataclass
class Usage:
    calls: int = 0
    input_tokens: int | None = 0
    output_tokens: int | None = 0

    def record(self, completion: Completion) -> None:
        self.input_tokens = _add_usage(self.input_tokens, completion.input_tokens)
        self.output_tokens = _add_usage(self.output_tokens, completion.output_tokens)


def _add_usage(total: int | None, current: int | None) -> int | None:
    return total + current if total is not None and current is not None else None


@dataclass(frozen=True)
class RunResult:
    outcome: str
    message: str
    base_commit: str | None
    attempts: int
    calls: int
    input_tokens: int | None
    output_tokens: int | None
    provider_cost_usd: int
    patch: str = ""


class CallBudgetExceeded(RuntimeError):
    pass


class AgentRuntime:
    def __init__(self, provider: Provider) -> None:
        self.provider = provider

    async def run(self, root: Path, task: Task, budget: Budget) -> RunResult:
        deadline = monotonic() + budget.seconds
        usage = Usage()
        attempts = 0
        commit = None
        patch = ""
        outcome = "attempts_exhausted"
        message = "No proposal passed checks and review within the attempt budget"
        try:
            async with asyncio.timeout(budget.seconds):
                snapshot = read_snapshot(root, task.files, deadline)
                commit = snapshot.commit
                feedback: list[str] = []
                for attempts in range(1, budget.attempts + 1):
                    proposal = await self._complete(
                        "editor",
                        Proposal,
                        {
                            "task": task.model_dump(),
                            "files": snapshot.files,
                            "feedback": feedback,
                            "response": "Return complete replacement text for each changed file.",
                        },
                        budget,
                        deadline,
                        usage,
                    )
                    try:
                        edits = Proposal.model_validate_json(proposal)
                        files = snapshot.apply(edits)
                    except ValidationError:
                        feedback = ["The editor response failed proposal validation."]
                        continue
                    except RepositoryError as error:
                        feedback = [str(error)]
                        continue

                    feedback = check_files(task, files)
                    if feedback:
                        continue
                    candidate = snapshot.patch(files)
                    if not candidate:
                        feedback = ["The proposal must change an allowed file."]
                        continue
                    response = await self._complete(
                        "reviewer",
                        Review,
                        {
                            "task": task.model_dump(),
                            "patch": candidate,
                            "response": "Check the patch against the requested task.",
                        },
                        budget,
                        deadline,
                        usage,
                    )
                    try:
                        review = Review.model_validate_json(response)
                    except ValidationError:
                        feedback = ["The reviewer response failed validation."]
                        continue
                    if review.approved:
                        if monotonic() >= deadline:
                            raise TimeoutError
                        patch = candidate
                        outcome, message = "passed", "Checks and review passed"
                        break
                    feedback = [
                        review.feedback or "The reviewer rejected the proposal."
                    ]
        except CallBudgetExceeded:
            outcome, message = (
                "calls_exhausted",
                "The model call budget was exhausted",
            )
        except TimeoutError:
            outcome, message = "deadline_exceeded", "The run reached its deadline"
        except (ProviderError, RepositoryError) as error:
            outcome, message = "failed", str(error)

        return RunResult(
            outcome=outcome,
            message=message,
            base_commit=commit,
            attempts=attempts,
            calls=usage.calls,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            provider_cost_usd=0,
            patch=patch,
        )

    async def _complete(
        self,
        role: Role,
        contract: type[Proposal] | type[Review],
        prompt: dict,
        budget: Budget,
        deadline: float,
        usage: Usage,
    ) -> str:
        if usage.calls >= budget.calls:
            raise CallBudgetExceeded
        seconds = deadline - monotonic()
        if seconds <= 0:
            raise TimeoutError
        contents = json.dumps(prompt, ensure_ascii=False)
        if len(contents.encode("utf-8")) > 4 * MAX_MODEL_BYTES:
            raise ProviderError("Model request exceeds the byte limit")
        usage.calls += 1
        try:
            completion = await self.provider.complete(
                role,
                contents,
                contract.model_json_schema(),
                budget.output_tokens,
                seconds,
            )
        except (ProviderError, TimeoutError, asyncio.CancelledError):
            if self.provider.name != "mock":
                usage.input_tokens = usage.output_tokens = None
            raise
        usage.record(completion)
        if len(completion.text.encode("utf-8")) > MAX_MODEL_BYTES:
            raise ProviderError("Model response exceeds the byte limit")
        return completion.text


def check_files(task: Task, files: dict[str, str]) -> list[str]:
    failures: list[str] = []
    for check in task.checks:
        content = files[check.path]
        if check.kind == "contains":
            if check.text is not None and check.text not in content:
                failures.append(f"{check.path}: required text is missing")
        elif check.kind == "python_syntax":
            try:
                compile(content, "<candidate>", "exec", dont_inherit=True)
            except (SyntaxError, ValueError, RecursionError):
                failures.append(f"{check.path}: Python syntax check failed")
        else:
            try:
                json.loads(content)
            except (ValueError, RecursionError):
                failures.append(f"{check.path}: JSON check failed")
    return failures
