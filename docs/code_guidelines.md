# Code Style

Python tooling is configured in `pyproject.toml`. Use Python 3.14 and uv:

```shell
uv sync
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest
```

Ruff handles formatting, import sorting, and linting with a line length of 120.
Apply changes with `uv run ruff check --fix .` and `uv run ruff format .`.
Ty checks the integration sources using the environment installed by uv.

Add runtime dependencies with `uv add LIBRARY` and development tools with
`uv add --dev TOOL`, or select a specific group with `uv add --group typing TOOL`.
Commit both `pyproject.toml` and `uv.lock`. Commands automatically reconcile the
lockfile; use `uv lock --upgrade-package PACKAGE` for a deliberate upgrade.
