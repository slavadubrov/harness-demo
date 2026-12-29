# harness-demo

A small lab that shows why an agent's "done" is not proof. A runner checks the submitted files itself, and it accepts
only the exact files that it checked.

A harness is the code around a model: its instructions, checks, retries and limits. The lab is for engineers who build
or review coding agents. It belongs to the article
[Harness Engineering for AI Agents: Verifying Completion](https://slavadubrov.com/blog/2026/07/22/ai-agent-harness-engineering/)
and has three independent parts:

| Part | Command | Model |
| --- | --- | --- |
| [Check a submission](#check-a-submission) and reject a false "all tests passed" | `make fixtures` | none |
| [Measure one part of a harness at a time](#measure-one-part-at-a-time), with invented tasks | `make run` | none |
| [Ask a model](#ask-a-model) with and without the result of the check | `make live` | OpenAI, less than one cent |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/claim-and-count.dark.svg">
  <img alt="Two submissions are checked on the same three texts. The first one passes one of three and is not accepted, although its note says that all tests passed. The second one passes all three and is accepted. After a later change of one setting its files have another SHA-256, and the pass no longer counts." src="docs/diagrams/claim-and-count.svg" width="840">
</picture>

## Check a submission

You need [uv](https://docs.astral.sh/uv/), Git and Make. There is nothing to configure:

```bash
git clone https://github.com/slavadubrov/harness-demo
cd harness-demo
make fixtures
```

It prints one JSON report for each submission of the figure. These lines of the second report, for `fixtures/failing`,
decide:

```text
  "accepted": false,
    "artifact_sha256": "70e6ce6f…",
    "exit_code": 1,
    "stdout": "{\"schema\": true, \"passed\": 1, \"total\": 3}\n",
    "status": "failed",
```

A submission is a folder. In real life it would hold a code change. Here it holds three settings for cleaning a text, so
that the check needs no sandbox and takes a moment. The runner accepts it if all of this is true:

- A separate Python process has checked it, ended with exit code 0 and passed all held-out cases. The agent does not get
  these cases.
- The folder still has the files that were checked. The SHA-256 covers every path, permission and byte, also of files
  that Git ignores.
- The task and the checker are still the same.

To check your own settings, edit `fixtures/passing/config.json` and run
`uv run --locked harness-eval fixture fixtures/passing`. It exits with 0 for accepted, 1 for not accepted and 2 for wrong
input. [An edit invalidates the pass](docs/evaluation.md#an-edit-invalidates-the-pass) shows the last step of the figure
in 20 lines of Python.

## Measure one part at a time

If you add a retry policy, an evaluator and a context reset together and more tasks pass, you do not know which one
helped. The second part of the lab shows how to find out. It is a simulation: the 12 tasks and what each of them needs
are invented.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/remove-one-part.dark.svg">
  <img alt="A grid of 12 invented tasks and five harness parts. With no parts 1 task passes, with a retry policy 2, with a progress handoff 5, and with three more parts at once all 12. With all parts minus one, 4 tasks fail without the retry policy, 5 without the progress handoff, 4 without the evaluator, 5 without fail-closed acceptance and 2 without the context reset." src="docs/diagrams/remove-one-part.svg" width="840">
</picture>

`make run` prints both results as tables: the four configurations of the figure, and the five comparisons in which one
part is missing. `make failures` also prints why each task fails. The numbers follow from rules in
[`model.py`](src/harness_ablation/model.py) and say nothing about a real agent. The method is what you can copy: the same
tasks, one difference. [The simulation](docs/simulation.md) explains the rules.

## Ask a model

Does a model write better settings when it sees the result of the check? The third part holds two conversations with the
same model for each task. After the first answer, one says "Review your configuration again", and the other sends the
result of the check. [The live experiment](docs/evaluation.md#the-live-experiment) shows both.

```bash
cp .env.example .env    # then add your OPENAI_API_KEY
make live               # one task, one trial: 4 calls with gpt-6-luna
make live TASK=all TRIALS=3 MODEL=gpt-6-luna    # 36 calls
```

A call may return at most 1,024 tokens. The report in `report/` holds both answers, their results and the tokens that
OpenAI counted. "No difference" is a valid result: these tasks are easy, and a model can be right at once.

## Use it for your own checks

- **A new task for the same settings:** add an `EvalTask` with examples and held-out cases to
  [`suite.py`](src/harness_ablation/suite.py). The commands find it by its name.
- **Another kind of submission:** replace [`grader.py`](src/harness_ablation/grader.py). It gets the submitted text and
  the cases as JSON and prints how many cases pass. [`runner.py`](src/harness_ablation/runner.py) selects the file to
  check and applies the acceptance rule.
- **Another model or agent:** give `run_experiment` your own function. It gets a request and returns a `Reply`.

[Extend the lab](docs/evaluation.md#extend-the-lab) has the details.

## Limits

- The submission is data and the runner never executes it. To check real code you need a sandbox: `python -I` separates
  imports, not permissions.
- The runner, the tasks and the reports must be out of the agent's reach. A report is a record, not a signed proof.
- The three live tasks are tiny and public. They do not measure how good a coding agent is.

## Development

```bash
make setup    # installs the OpenAI package too; the tests use it without a network
make check    # Ruff, Pyrefly, Skylos and the tests
```

`make help` lists all targets. Python 3.14 is the default; 3.12 is the oldest supported version. The simulation is in
`model.py` and `cli.py`, the runner in `artifacts.py`, `suite.py`, `grader.py` and `runner.py`, and the live experiment in
`provider.py` and `experiment.py`.

License: [MIT](LICENSE).
