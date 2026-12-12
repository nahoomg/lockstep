.PHONY: check fmt test types demo
check:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	uv run pytest -q
fmt:
	uv run ruff format .
	uv run ruff check --fix .
test:
	uv run pytest -q
types:
	uv run mypy
demo:
	uv run lockstep demo
