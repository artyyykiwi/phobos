# Phobos

An async Discord framework for Python 3.12, 3.13 and 3.14. It is one package, and every part also works alone: only the gateway, only REST, only voice, or only the events.

**Phobos is being written, and most parts are still missing.** It is not on PyPI, and the `phobos` package there is a different project.

## Work on Phobos

You need [uv](https://docs.astral.sh/uv/). It creates the virtual environment and installs the exact versions from `uv.lock`.

```bash
uv sync --all-extras
```

Run it again after you pull, or after you change `pyproject.toml` or `uv.lock`.

Run the full check before you call any work done:

```bash
uv run ruff format . && uv run ruff check . && uv run mypy && uv run pyright && uv run lint-imports && uv run pytest -q
```

Run the tests on every supported version of Python:

```bash
(set -e; for version in 3.12 3.13 3.14; do uv run --isolated --all-extras --python $version pytest -q; done)
```
