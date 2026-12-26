"""The type checkers find the mistakes that the design promises."""

import json
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).parents[2]
MISTAKES = ROOT / "tests" / "project" / "type_mistakes.py"


def run(*command: str) -> str:
    """Runs a tool of this Python from the project folder."""
    result = subprocess.run(
        [sys.executable, "-m", *command, str(MISTAKES)],
        cwd=ROOT,
        check=False,  # Both tools must find mistakes here.
        capture_output=True,
        text=True,
        timeout=240,  # It checks everything anew, also on a slow computer.
    )
    assert result.returncode == 1, result.stdout + result.stderr
    return result.stdout


def lines_from_mypy() -> set[int]:
    pytest.importorskip("mypy")
    # The mistakes must not end up in the cache of the real check.
    output = run("mypy", "--cache-dir", ".mypy_cache/mistakes")
    pattern = rf"{MISTAKES.name}:(\d+): error"
    return {int(line) for line in re.findall(pattern, output)}


def lines_from_pyright() -> set[int]:
    pytest.importorskip("pyright")
    output = run("pyright", "--outputjson", "--pythonpath", sys.executable)
    return {
        problem["range"]["start"]["line"] + 1
        for problem in json.loads(output)["generalDiagnostics"]
    }


@pytest.mark.parametrize("find_lines", [lines_from_mypy, lines_from_pyright])
def test_every_mistake_is_found_and_nothing_else(find_lines) -> None:
    lines = MISTAKES.read_text(encoding="utf-8").splitlines()
    wrong = {
        number
        for number, line in enumerate(lines, 1)
        if line.endswith("  # wrong")
    }

    assert find_lines() == wrong
