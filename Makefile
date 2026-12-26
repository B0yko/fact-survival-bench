.PHONY: demo test test-no-node lint results check

demo:
	uv run fact-survival demo

test:
	uv run pytest -q

# The supported no-Node mode: every `node` hidden from PATH, fallback expectations asserted.
test-no-node:
	uv sync --frozen
	scripts/without-node.sh .venv/bin/python -m pytest -q

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy src

# Rewrites results/ and the generated blocks of README.md from a fresh run.
results:
	uv run fact-survival results

# Fails if results/ or the README numbers differ from a fresh run (CI runs this).
check:
	uv run fact-survival results --check
