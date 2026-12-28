.PHONY: run failures fixtures test lint format typecheck check

UV = uv run --locked --extra live

run:
	uv run --locked harness-ablation

failures:
	uv run --locked harness-ablation --show-failures

fixtures:
	uv run --locked harness-eval fixture fixtures/passing

# Development checks install the optional SDK to exercise its mocked transport.
# They never load .env or make API calls.
test:
	$(UV) python -m unittest discover -s tests -v

lint:
	$(UV) ruff check .

format-check:
	$(UV) ruff format --check .

typecheck:
	$(UV) mypy src

check: lint format-check typecheck test

.PHONY: setup format types scan check

setup:
	uv sync --locked

format:
	uv run --locked ruff check --fix .
	uv run --locked ruff format .

types:
	uv run --locked --extra live pyrefly check

scan:
	SKYLOS_NO_TELEMETRY=1 uv run --locked skylos . --exclude .skylos/cache -a --gate --no-upload --no-clipboard --format concise

check: types scan
