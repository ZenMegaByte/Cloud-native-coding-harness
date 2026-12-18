import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from opentelemetry.trace import StatusCode
from prprdk_telemetry import Telemetry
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
    trace_id: str | None
    patch: str = ""


class CallBudgetExceeded(RuntimeError):
    pass


class AgentRuntime:
    def __init__(self, provider: Provider, telemetry: Telemetry | None = None) -> None:
        self.provider = provider
        self.telemetry = telemetry if telemetry is not None else Telemetry.disabled()
        meter = self.telemetry.meter
        self.run_count = meter.create_counter("prprdk.agent.runs")
        self.run_duration = meter.create_histogram(
            "prprdk.agent.run.duration", unit="s"
        )
        self.call_count = meter.create_counter("prprdk.agent.provider.calls")
        self.token_count = meter.create_counter("prprdk.agent.provider.tokens")
        self.cost = meter.create_counter("prprdk.agent.provider.cost_usd")

    async def run(self, root: Path, task: Task, budget: Budget) -> RunResult:
        started = monotonic()
        deadline = started + budget.seconds
        usage = Usage()
        attempts = 0
        commit = None
        patch = ""
        outcome = "attempts_exhausted"
        message = "No proposal passed checks and review within the attempt budget"
        labels = {"provider": self.provider.name}

        with self.telemetry.tracer.start_as_current_span(
            "agent.run",
            attributes=labels,
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            try:
                async with asyncio.timeout(budget.seconds):
                    with self.telemetry.tracer.start_as_current_span(
                        "agent.repository.read",
                        record_exception=False,
                        set_status_on_exception=False,
                    ):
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
                            feedback = [
                                "The editor response failed proposal validation."
                            ]
                            continue
                        except RepositoryError as error:
                            feedback = [str(error)]
                            continue

                        with self.telemetry.tracer.start_as_current_span(
                            "agent.checks"
                        ) as checks:
                            feedback = check_files(task, files)
                            checks.set_attribute("checks.failed", len(feedback))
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

            labels["outcome"] = outcome
            span.set_attribute("outcome", outcome)
            span.set_attribute("attempts", attempts)
            if outcome != "passed":
                span.set_status(StatusCode.ERROR)
            context = span.get_span_context()
            trace_id = f"{context.trace_id:032x}" if context.is_valid else None
            self.run_count.add(1, labels)
            self.run_duration.record(monotonic() - started, labels)
            self.cost.add(0, {"provider": self.provider.name})

        return RunResult(
            outcome=outcome,
            message=message,
            base_commit=commit,
            attempts=attempts,
            calls=usage.calls,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            provider_cost_usd=0,
            trace_id=trace_id,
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
        labels = {"provider": self.provider.name, "role": role}
        with self.telemetry.tracer.start_as_current_span(
            "agent.provider.complete",
            attributes=labels,
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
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
                span.set_status(StatusCode.ERROR)
                self.call_count.add(1, {**labels, "outcome": "failed"})
                raise
            self.call_count.add(1, {**labels, "outcome": "received"})
            usage.record(completion)
            for direction, count in (
                ("input", completion.input_tokens),
                ("output", completion.output_tokens),
            ):
                if count is not None:
                    self.token_count.add(count, {**labels, "direction": direction})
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
