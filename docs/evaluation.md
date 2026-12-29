# How the checks work

The [README](../README.md) shows the results. This page explains the runner, the live experiment, and how to extend them.

## Follow one run

1. A task has an instruction, two public examples and three held-out cases ([`suite.py`](../src/harness_ablation/suite.py)).
2. `capture` reads every file of the submitted folder into memory: path, permissions and content. It also reads files that
   Git ignores. It skips the `.git` folder, and it refuses links, `.env*` files, more than 32 files and more than 64 KiB.
3. `grade` copies the checker into a new temporary folder and starts it as a separate process: `python -I grader.py`,
   5 seconds at most. The checker reads `config.json`, applies the settings to each case and compares the results. It
   never runs submitted code, and it does not get the other files.
4. `accepts` reads the folder again and compares the SHA-256 of the files, the task and the checker with the report.

`make fixtures` and `make live` use the same checker. The simulation of `make run` does not use it.

## An edit invalidates the pass

Save this as `stale_pass.py` and start it from the repository with `uv run --locked python stale_pass.py`. It prints
nothing if every assertion holds.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from harness_ablation.artifacts import capture
from harness_ablation.runner import accepts, grade
from harness_ablation.suite import SUITE

with TemporaryDirectory() as directory:
    root = Path(directory)
    config = root / "config.json"
    config.write_text('{"strip": true, "case": "lower", "separator": "-"}')
    snapshot = capture(root)
    evidence = grade(snapshot, SUITE[0])
    assert accepts(root, SUITE[0], evidence)

    config.write_text('{"strip": true, "case": "upper", "separator": "-"}')
    assert not accepts(root, SUITE[0], evidence)
    assert grade(snapshot, SUITE[0]).status == "passed"
```

The first files still pass, but they are no longer the files in the folder. Two rules follow for a real harness: stop all
writers while you capture, and use the captured content for the next step instead of reading the folder again.

## Read a report

```bash
uv run --locked harness-eval fixture fixtures/passing --output report/pass.json
```

| Field | Meaning |
| --- | --- |
| `lane` | `fixture` or `live` |
| `artifact` | every submitted file: path, permissions and content in hexadecimal |
| `artifact_sha256` | SHA-256 of that list |
| `task_sha256`, `grader_sha256` | SHA-256 of the task with all its cases, and of the checker |
| `command` | the Python program and `-I grader.py` |
| `split` | `examples` (public) or `holdout`; only `holdout` can lead to acceptance |
| `exit_code`, `stdout`, `stderr` | what the process returned; `exit_code` is `null` if it did not finish |
| `status` | `passed`, `failed`, `invalid_artifact`, `timeout` or `runner_error` |
| `python`, `duration_seconds` | the Python version and the time |

Keep reports where the agent cannot write. If somebody sends you a report, do not trust its `accepted: true`: restore the
files from `artifact` and check them again.

## The live experiment

It asks one question: does the result of the public check improve the final settings, if both sides get two calls?

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/one-message-differs.dark.svg">
  <img alt="Both arms send the task and two examples, get a first configuration and check it. The arm blind-retry then says: review your configuration again. The arm check-feedback sends the result of the check instead. The final configuration of both arms is scored on three held-out cases that no request contains." src="diagrams/one-message-differs.svg" width="840">
</picture>

- **Both sides get the same budget.** Two calls each, with the same limit of tokens, also if the first answer is right.
  Without the second call for `blind-retry`, a better result could come from the extra try.
- **The final answer counts,** not the better of the two.
- **The order changes.** Every second trial starts with the other arm.
- **The first answers can differ.** Each arm asks the model on its own.
- **Reasoning goes back to the model.** The second request contains the encrypted reasoning of the first answer.
  `--drop-reasoning` leaves it out; that is another experiment.

`harness-eval live --help` lists the options. The report holds the settings, the tasks, the SHA-256 of all source files,
the versions of Python and of the OpenAI package, and both model names: the one you asked for and the one that answered.
It does not hold the conversation.

### Failures stay in the count

The runner never repeats a call. If OpenAI refuses, stops an answer at the limit or does not finish it, the experiment
ends. The rows that did not run keep the status `not_run_after_provider_failure`, and `planned` counts them. An unfinished
answer is never checked. `usage_known` becomes `false`, because the tokens of the failed call are unknown.

Compare the arms with `paired`: it counts wins and ties only where both arms have a scored answer, and `excluded_pairs`
says how many pairs are missing. If you interrupt a run, its report keeps the status `running`; do not use it.

A call has a time limit of 30 seconds for each network operation, and there is no limit in dollars.

## Extend the lab

**A task.** Add an `EvalTask` to `suite.py` with a name, an instruction, examples and held-out cases. No text may appear in
both lists. Add an empty text, Unicode and whitespace. Check one right and one wrong configuration with `grade` before
you pay for calls.

**Another model or agent.** `run_experiment` takes any function that gets a request and returns a `Reply`. The tests use a
scripted one ([`test_experiment.py`](../tests/test_experiment.py)). Raise `ProviderFailure` for an answer that is not
complete, and report the real token counts.

**Another kind of submission.** Write a checker that reads the submission as data, and keep it out of the agent's reach. If
you must run submitted code, `python -I` is not enough: you need a sandbox, rules for the network and for packages, and
limits for all processes.

**A real comparison.** Three public tasks say nothing about a model in general. Collect tasks from your own domain, keep a
part of them for the final measurement, repeat them, and calculate the uncertainty over tasks, not over calls. Let a
person check that the tasks are fair.

## What the tests protect

`make check` runs these cases, and each of them must fail:

- wrong settings with a note that says "All checks passed"
- a submission with its own `grader.py` or with the option `skip_checks`
- a JSON file with a key twice, a wrong type or a missing setting
- an old pass after a change of a tracked, ignored or new file
- a pass for another task, another checker or only for the public examples
- a timeout, a process that does not start, and an answer that does not finish

## Sources

- [Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices), OpenAI: define
  the goal, the data and the metric before you compare.
- [Reasoning models](https://developers.openai.com/api/docs/guides/reasoning), OpenAI: how to send reasoning back with
  `store=False`.
- [Misalignment monitoring](https://developers.openai.com/api/docs/guides/safety-checks/misalignment-monitoring), OpenAI:
  the error code that stops an answer.
