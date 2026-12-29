# The simulation

`make run` shows how to measure the parts of a harness one at a time. It calls no model. The tasks, the results and the
token counts are invented, so that the rules behind them are easy to read. It belongs to the article
[Harness Engineering for AI Agents: Verifying Completion](https://slavadubrov.com/blog/2026/07/22/ai-agent-harness-engineering/).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/remove-one-part.dark.svg">
  <img alt="A grid of 12 invented tasks and five harness parts. A task passes if all the parts that it needs are switched on. The last configuration adds three parts at once. The bottom row counts the tasks that fail when one part is missing: 4, 5, 4, 5 and 2." src="diagrams/remove-one-part.svg" width="840">
</picture>

## The five parts

| Part | A task needs it if | Simulated cost |
| --- | --- | --- |
| retry policy | a tool call fails once | 180 tokens and a second attempt |
| progress handoff | the work continues in a new session | 220 tokens |
| evaluator | the agent overlooks a mistake in its own review | 420 tokens |
| fail-closed acceptance | it is unclear whether the work is done | 110 tokens |
| context reset | the work continues in a new session and is large (difficulty 5) | 300 tokens |

A task without a needed part fails, and `make failures` prints the reason. A part costs tokens only in tasks that need it.
Every run gives the same result:

```text
Cumulative harness matrix (synthetic teaching lab)
config             passed  success  avg_attempts  avg_simulated_tokens
-----------------  ------  -------  ------------  --------------------
bare-loop           1/12        8%          1.00                  1738
retry-only          2/12       17%          1.33                  1798
handoff-and-retry   5/12       42%          1.33                  1890
full-harness       12/12      100%          1.33                  2126

Leave-one-component-out ablations
component                 control  treatment  delta
-----------------------  -------  ---------  -----
retry_policy              8/12    12/12       +4
progress_handoff          7/12    12/12       +5
evaluator                 8/12    12/12       +4
fail_closed_acceptance    7/12    12/12       +5
context_reset            10/12    12/12       +2
```

## Why there are two tables

The first table adds parts step by step. It shows that the full harness passes more tasks and costs more tokens. Its last
step adds three parts at once, so it cannot say which of them helped.

The second table compares the full harness with the same harness minus one part. Only one thing differs, so the difference
belongs to that part. `validate_ablation_pairs` in [`model.py`](../src/harness_ablation/model.py) refuses a pair that
differs in more than one part.

## Use the method for a real agent

Replace the invented tasks with your own, and the simulated tokens with the numbers from your traces. Keep the model, the
tasks, the environment and the scoring rule the same while you change one part. Measure success, mistakes that reach the
user, time, cost, retries and the time that people spend on review. [How the checks work](evaluation.md) describes a small
experiment with a real model.
