"""How Phobos names a function that people gave it.

An error and a log need a name. But `functools.partial` shows everything
that stands in it, and that can be the password of a database.
"""

from collections.abc import AsyncGenerator, Callable
import contextlib
import datetime
import functools
from typing import Any

import pytest

from fake_discord import waiting
from phobos import callables
from phobos import errors
from phobos import hooks
from phobos import shared
from phobos import tasks

PASSWORD = "db-password"
SOON = datetime.timedelta(milliseconds=1)


def work_at_once(password: str, *values: object) -> None:
    """Can neither wait nor open something."""


async def work_on(password: str, more: object) -> None:
    """Wants one value more than it gets."""


async def work(password: str) -> None:
    raise OSError("The database is away")


class Reports:
    """Is an object that somebody calls."""

    async def send(self, password: str) -> None: ...

    def __call__(self) -> None: ...

    def __repr__(self) -> str:
        return PASSWORD


@pytest.mark.parametrize(
    ("function", "name"),
    [
        (work, "work"),
        (functools.partial(work, PASSWORD), "work"),
        (functools.partial(functools.partial(work), PASSWORD), "work"),
        (functools.partial(Reports().send, PASSWORD), "Reports.send"),
        (Reports, "Reports"),
        (Reports(), "Reports"),
        (functools.partial(Reports()), "Reports"),
        (len, "len"),
        (5, "5"),
    ],
)
def test_a_name_shows_nothing_else(
    function: Callable[..., Any], name: str
) -> None:
    assert callables.get_name(function) == name


def test_a_name_leaves_out_where_a_function_was_written() -> None:
    class Local:
        def send(self) -> None: ...

    assert callables.get_name(Local().send) == "Local.send"


# Mistakes, and what the log says.


@contextlib.asynccontextmanager
async def open_too_much(password: str, more: object) -> AsyncGenerator[str]:
    yield password


def _raise(problem: str) -> None:
    raise ValueError(problem)


MISTAKES: dict[str, Callable[[], object]] = {
    "timer": lambda: tasks.every(SOON)(
        functools.partial(work_at_once, PASSWORD)
    ),
    "timer-values": lambda: tasks.Timer(
        tasks.Every(SOON), functools.partial(work_on, PASSWORD)
    ),
    "opener": lambda: shared.Values().put_opener(
        str, functools.partial(work_on, PASSWORD, "more")
    ),
    "opener-values": lambda: shared.Values().put_opener(
        str, functools.partial(open_too_much, PASSWORD)
    ),
    "hook": lambda: hooks.hook(functools.partial(work_at_once, PASSWORD)),
    "limit": lambda: hooks.Limit(
        1, by=functools.partial(work_on, PASSWORD, "more")
    ),
    "waiting": lambda: _raise(
        callables.find_waiting_problem(
            functools.partial(work_at_once, PASSWORD)
        )
    ),
}


@pytest.mark.parametrize("name", list(MISTAKES))
def test_a_mistake_shows_no_value_of_a_partial(name: str) -> None:
    with pytest.raises(
        (ValueError, errors.PhobosError), match=r"work_|open_"
    ) as caught:
        MISTAKES[name]()

    assert PASSWORD not in str(caught.value)


async def test_a_timer_that_fails_shows_no_value_in_the_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    timer = tasks.Timer(tasks.Every(SOON), functools.partial(work, PASSWORD))

    timer.start()
    await waiting.until(lambda: caplog.records)
    timer.stop()
    await timer.wait()

    assert "The timer work failed" in caplog.messages
    assert PASSWORD not in "".join(caplog.messages)
