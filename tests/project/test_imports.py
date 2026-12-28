"""Every part must load alone, with only the packages it needs."""

from collections.abc import Iterator
from concurrent import futures
import importlib.resources
import os
import pathlib
import subprocess
import sys

import pytest

SOURCE = pathlib.Path(__file__).parents[2] / "src"

# Which parts may load which package. Everyone else must work without
# it, because most of these are only installed with an extra.
MAY_LOAD = {
    "aiohttp": {"gateway", "oauth", "restful", "sharding", "voice", "bot"},
    "av": {"audio"},
    "cryptography": set(),
    "davey": {"voice"},
    "nacl": {"endpoint", "voice"},
    "numpy": set(),
    "pytest": set(),
}

# pytest changes the real one for every test. A process that starts at
# that moment in another thread would fail.
ENVIRONMENT = dict(os.environ)

# Runs in the fresh process. Prints one loaded module per line.
PROBE = """
import importlib, sys
importlib.import_module(sys.argv[1])
print(*sys.modules, sep="\\n")
"""


def find_modules() -> list[str]:
    """Lists every module by its file, so a new one is never missed."""
    names = []
    for path in sorted(SOURCE.joinpath("phobos").rglob("*.py")):
        parts = path.relative_to(SOURCE).with_suffix("").parts
        if parts[-1] == "__init__":
            parts = parts[:-1]
        names.append(".".join(parts))
    return names


def load_alone(module: str) -> set[str]:
    """Imports one module in a new process and returns all it loaded."""
    # `python -c` looks in the working directory first, so this tests
    # these files even if another copy of Phobos is installed.
    result = subprocess.run(
        [sys.executable, "-c", PROBE, module],
        cwd=SOURCE,
        env=ENVIRONMENT,
        check=False,
        # All three are its own. This runs in a thread, and on Windows
        # pytest may exchange the ones of this process at any moment.
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return set(result.stdout.split())


@pytest.fixture(scope="module")
def processes() -> Iterator[dict[str, futures.Future[set[str]]]]:
    """Starts a few processes at once, because each one takes a moment."""
    pool = futures.ThreadPoolExecutor(4)
    yield {name: pool.submit(load_alone, name) for name in find_modules()}
    pool.shutdown(cancel_futures=True)


@pytest.mark.parametrize("module", find_modules())
def test_module_loads_alone(processes, module: str) -> None:
    loaded = processes[module].result()

    assert module in loaded
    part = module.removeprefix("phobos").removeprefix(".").split(".")[0]
    forbidden = {name for name, parts in MAY_LOAD.items() if part not in parts}
    assert not loaded & forbidden


def test_package_itself_loads_no_part() -> None:
    # Python runs `phobos/__init__.py` before every part, so an import
    # there would load for everyone.
    loaded = load_alone("phobos")

    assert {name for name in loaded if name.startswith("phobos")} == {"phobos"}


def test_package_says_it_is_typed() -> None:
    assert importlib.resources.files("phobos").joinpath("py.typed").is_file()
