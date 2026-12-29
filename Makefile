.DEFAULT_GOAL := help
.PHONY: help setup fixtures run failures live format lint types scan test check

# For `make live`. Change them on the command line: make live TASK=all TRIALS=3
MODEL ?= gpt-6-luna
TASK ?= slug
TRIALS ?= 1

help: ## List the targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-z0-9_-]+:.*## / {printf "  %-8s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Install the locked dependencies
	uv sync --locked --extra live

fixtures: ## Check the two example submissions: one is accepted, one is not
	uv run --locked harness-eval fixture fixtures/passing
	@# This submission is wrong, so the command must exit with code 1.
	uv run --locked harness-eval fixture fixtures/failing; test $$? -eq 1

run: ## Print the simulated ablation
	uv run --locked harness-ablation

failures: ## Print the simulated ablation and the reason for each failed task
	uv run --locked harness-ablation --show-failures

live: ## Paid: ask an OpenAI model with and without the check result; needs .env
	uv run --locked --extra live --env-file .env harness-eval live \
		--model $(MODEL) --task $(TASK) --trials $(TRIALS) \
		--output report/live-$$(date +%Y%m%d-%H%M%S).json

format: ## Sort imports, apply safe fixes, format
	uv run --locked ruff check --fix .
	uv run --locked ruff format .

lint: ## Ruff
	uv run --locked ruff check .
	uv run --locked ruff format --check .

types: ## Pyrefly
	uv run --locked --extra live pyrefly check

scan: ## Skylos: secrets, security findings, vulnerable dependencies
	SKYLOS_NO_TELEMETRY=1 uv run --locked skylos . -a --gate --no-upload --no-clipboard --format concise

test: ## Unit tests; they call no model
	uv run --locked --extra live python -m unittest discover -s tests

check: lint types scan test ## Everything above; run it before a commit
