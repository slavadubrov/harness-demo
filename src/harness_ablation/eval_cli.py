"""Check a submission offline, or run the paid experiment with a model."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from .artifacts import capture, write_json
from .runner import accepts, grade
from .suite import SUITE


def build_parser() -> argparse.ArgumentParser:
    names = [task.name for task in SUITE]
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)

    fixture = commands.add_parser("fixture", help="check a folder without a model")
    fixture.set_defaults(run=run_fixture)
    fixture.add_argument("directory", type=Path)
    fixture.add_argument("--task", choices=names, default="slug")
    fixture.add_argument("--output", type=Path, help="also save the report as JSON")

    live = commands.add_parser("live", help="paid: ask an OpenAI model")
    live.set_defaults(run=run_live)
    live.add_argument("--model", required=True)
    live.add_argument("--task", choices=[*names, "all"], default="slug")
    live.add_argument("--trials", type=int, default=1)
    live.add_argument("--max-output-tokens", type=int, default=1024)
    live.add_argument(
        "--reasoning-effort", choices=["low", "medium", "high"], default="low"
    )
    live.add_argument(
        "--drop-reasoning",
        action="store_true",
        help="do not send the model's reasoning back with the second call",
    )
    live.add_argument("--output", type=Path, required=True, help="a new JSON file")
    return parser


def run_fixture(args: argparse.Namespace) -> int:
    task = next(task for task in SUITE if task.name == args.task)
    if args.output and args.output.resolve().is_relative_to(args.directory.resolve()):
        raise ValueError("Write evidence outside the submitted directory")
    artifact = capture(args.directory)
    evidence = grade(artifact, task)
    accepted = accepts(args.directory, task, evidence)
    report = {
        "schema_version": 1,
        "lane": "fixture",
        "accepted": accepted,
        "artifact": artifact.manifest(),
        "evidence": asdict(evidence),
    }
    if args.output:
        write_json(args.output, report)
    print(json.dumps(report, indent=2))
    return 0 if accepted else 1


def run_live(args: argparse.Namespace) -> int:
    from .experiment import Settings, run_experiment
    from .provider import OpenAIProvider

    settings = Settings(
        args.model,
        args.trials,
        args.max_output_tokens,
        args.reasoning_effort,
        not args.drop_reasoning,
    )
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("Set OPENAI_API_KEY in .env; `make live` reads that file")
    if args.output.exists():
        raise ValueError(
            "Choose a new output path; existing live evidence is preserved"
        )
    tasks = tuple(task for task in SUITE if args.task in (task.name, "all"))
    provider = OpenAIProvider(key)
    try:
        report = run_experiment(tasks, settings, provider.generate, args.output)
    finally:
        provider.close()
    print(
        json.dumps({"status": report["status"], "summary": report["summary"]}, indent=2)
    )
    return 0 if all(row["status"] == "passed" for row in report["trials"]) else 1


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except (OSError, ValueError, ImportError) as exc:
        print(f"harness-eval: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
