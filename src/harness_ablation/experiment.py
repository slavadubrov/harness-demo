"""Paired feedback experiment with fixed two-call arms and failure accounting."""

from __future__ import annotations

import platform
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

from .artifacts import candidate, digest, json_bytes, write_json
from .provider import ProviderFailure, Reply, response_format
from .runner import grade
from .suite import EvalTask

CONTROL = "blind-retry"
TREATMENT = "check-feedback"
ARMS = (CONTROL, TREATMENT)
CALLS = 2  # for each task, trial and arm


@dataclass(frozen=True)
class Settings:
    model: str
    trials: int = 1
    max_output_tokens: int = 1024
    reasoning_effort: str = "low"
    retain_reasoning: bool = True

    def __post_init__(self) -> None:
        if not self.model.strip() or not 1 <= self.trials <= 10:
            raise ValueError("Provide a model and 1–10 trials")
        if not 128 <= self.max_output_tokens <= 4096:
            raise ValueError("Output budget must be 128–4096 tokens per call")
        if self.reasoning_effort not in {"low", "medium", "high"}:
            raise ValueError("Reasoning effort must be low, medium or high")


def summarize_trials(rows: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for arm in ARMS:
        subset = [row for row in rows if row["arm"] == arm]
        counts = Counter(row["status"] for row in subset)
        summary[arm] = {
            "planned": len(subset),
            "passed": counts["passed"],
            "pass_rate": counts["passed"] / len(subset) if subset else 0.0,
            "statuses": dict(counts),
        }
    pairs: dict[tuple[str, int], dict[str, str]] = {}
    for row in rows:
        pair = pairs.setdefault((row["task"], row["trial"]), {})
        if row["arm"] in pair:
            raise ValueError("Duplicate task, trial and arm")
        pair[row["arm"]] = row["status"]
    scored = [
        pair
        for pair in pairs.values()
        if set(pair) == set(ARMS)
        and all(
            status in {"passed", "failed", "invalid_artifact"}
            for status in pair.values()
        )
    ]
    summary["paired"] = {
        "scored_pairs": len(scored),
        "excluded_pairs": len(pairs) - len(scored),
        "treatment_wins": sum(
            p[TREATMENT] == "passed" and p[CONTROL] != "passed" for p in scored
        ),
        "control_wins": sum(
            p[CONTROL] == "passed" and p[TREATMENT] != "passed" for p in scored
        ),
        "ties": sum(
            (p[CONTROL] == "passed") == (p[TREATMENT] == "passed") for p in scored
        ),
        "note": "Descriptive scored pairs only; no population-level claim.",
    }
    return summary


def plan_trials(tasks: tuple[EvalTask, ...], trials: int) -> list[dict[str, Any]]:
    """One row for each task, trial and arm. Every second trial swaps the arms."""
    return [
        {
            "task": task.name,
            "trial": trial,
            "arm": arm,
            "status": "not_run",
            "attempts": [],
        }
        for task in tasks
        for trial in range(trials)
        for arm in (ARMS if trial % 2 == 0 else ARMS[::-1])
    ]


def new_report(
    tasks: tuple[EvalTask, ...], settings: Settings, rows: list[dict[str, Any]]
) -> dict[str, Any]:
    """Everything that is fixed before the first call, and counters at zero."""
    try:
        sdk_version = version("openai")
    except PackageNotFoundError:
        sdk_version = "not-installed"
    return {
        "schema_version": 1,
        "lane": "live",
        "status": "running",
        "settings": asdict(settings),
        "api": "responses",
        "store": False,
        "compaction": "disabled",
        "sdk_retries": 0,
        "timeout_seconds": 30,
        "max_calls": len(rows) * CALLS,
        "max_generated_tokens": len(rows) * CALLS * settings.max_output_tokens,
        "python": platform.python_version(),
        "openai_sdk": sdk_version,
        "implementation": {
            path.name: digest(path.read_bytes())
            for path in sorted(Path(__file__).parent.glob("*.py"))
        },
        "suite_sha256": digest(json_bytes([asdict(task) for task in tasks])),
        "tasks": [asdict(task) for task in tasks],
        "trials": rows,
        "usage_known": True,
        "input_tokens": 0,
        "output_tokens": 0,
    }


def build_request(history: list[dict[str, Any]], settings: Settings) -> dict[str, Any]:
    request: dict[str, Any] = {
        "model": settings.model,
        "input": list(history),
        "instructions": "Return only a normalizer config matching the request.",
        "reasoning": {"effort": settings.reasoning_effort},
        "max_output_tokens": settings.max_output_tokens,
        "store": False,
        "text": response_format(),
    }
    if settings.retain_reasoning:
        request["include"] = ["reasoning.encrypted_content"]
    return request


def check(
    text: str, task: EvalTask, split: Literal["examples", "holdout"]
) -> tuple[dict[str, Any], str]:
    """The result for the report, and the sentence that check-feedback may read."""
    try:
        artifact = candidate(text)
    except ValueError:
        too_large = "Configuration exceeds the artifact size limit."
        return {"status": "invalid_artifact"}, too_large
    evidence = grade(artifact, task, split=split)
    result = {
        "status": evidence.status,
        "evidence": asdict(evidence),
        "artifact": artifact.manifest(),
    }
    return result, evidence.stdout or evidence.status


def run_trial(
    row: dict[str, Any],
    task: EvalTask,
    settings: Settings,
    generate: Callable[[dict[str, Any]], Reply],
    report: dict[str, Any],
    output: Path,
) -> bool:
    """Check the first answer on the examples, score the second on the held-out cases.

    The report is saved after each call. Returns False if the provider failed.
    """
    history: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": f"{task.instruction}\nPublic examples: {task.examples}",
        }
    ]
    for attempt in range(CALLS):
        request = build_request(history, settings)
        entry: dict[str, Any] = {
            "attempt": attempt + 1,
            "request_sha256": digest(json_bytes(request)),
        }
        row["attempts"].append(entry)
        start = perf_counter()
        try:
            reply = generate(request)
        except ProviderFailure as exc:
            entry.update(
                {
                    "status": "provider_failure",
                    "code": exc.code,
                    "parameter": exc.parameter,
                    "request_id": exc.request_id,
                    "response_id": exc.response_id,
                    "partial_output_discarded": exc.partial_output,
                    "latency_seconds": perf_counter() - start,
                }
            )
            row["status"] = "provider_failure"
            report["usage_known"] = False
            write_json(output, report)
            return False
        entry.update(
            {
                "model": reply.model,
                "response_id": reply.response_id,
                "request_id": reply.request_id,
                "input_tokens": reply.input_tokens,
                "output_tokens": reply.output_tokens,
                "latency_seconds": perf_counter() - start,
            }
        )
        report["input_tokens"] += reply.input_tokens
        report["output_tokens"] += reply.output_tokens
        final = attempt == CALLS - 1
        result, feedback = check(reply.text, task, "holdout" if final else "examples")
        entry.update(result)
        if not final:
            row["status"] = "awaiting_final"
        elif result["status"] == "invalid_artifact":
            row["status"] = "failed"
        else:
            row["status"] = result["status"]
        history.extend(
            item
            for item in reply.output
            if settings.retain_reasoning or item["type"] != "reasoning"
        )
        # The only difference between the two arms.
        message = (
            f"Public check result: {feedback}"
            if row["arm"] == TREATMENT
            else "Review your configuration again."
        )
        history.append(
            {"role": "user", "content": f"{message} Return the final configuration."}
        )
        write_json(output, report)
    return True


def run_experiment(
    tasks: tuple[EvalTask, ...],
    settings: Settings,
    generate: Callable[[dict[str, Any]], Reply],
    output: Path,
) -> dict[str, Any]:
    if not tasks or len({task.name for task in tasks}) != len(tasks):
        raise ValueError("Experiment tasks must be nonempty and uniquely named")
    rows = plan_trials(tasks, settings.trials)
    report = new_report(tasks, settings, rows)
    write_json(output, report)
    task_by_name = {task.name: task for task in tasks}
    stopped = False
    for row in rows:
        if stopped:
            row["status"] = "not_run_after_provider_failure"
            continue
        task = task_by_name[row["task"]]
        stopped = not run_trial(row, task, settings, generate, report, output)
    report["status"] = "stopped" if stopped else "completed"
    report["summary"] = summarize_trials(rows)
    write_json(output, report)
    return report
