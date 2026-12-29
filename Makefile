.PHONY: demo test test-no-node lint results check

demo:
	uv run --locked --offline fact-survival demo

test:
	uv run --locked --offline pytest -q

# The supported no-Node mode: every `node` hidden from PATH, fallback expectations asserted.
test-no-node:
	uv sync --locked
	scripts/without-node.sh .venv/bin/python -m pytest -q

lint:
	uv run --locked --offline ruff check .
	uv run --locked --offline ruff format --check .
	uv run --locked --offline mypy src

# Rewrites results/ and the generated blocks of README.md from a fresh run.
results:
	uv run --locked --offline fact-survival results

# Fails if results/ or the README numbers differ from a fresh run (CI runs this).
check:
	uv run --locked --offline fact-survival results --check
