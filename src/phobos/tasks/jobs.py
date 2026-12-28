"""Work that runs once, beside everything else."""

import asyncio
from collections.abc import Callable, Coroutine
import contextvars
import datetime
import logging
import math
import random
from typing import Any, Final

from phobos import callables

_log = logging.getLogger(__name__)

_BEAT: Final = 0.05
"""The seconds between two looks at a job that must end, on average."""


def start_job[T](
    work: Coroutine[Any, Any, T],
    *,
    name: str | None = None,
    after: datetime.timedelta | float | None = None,
    check: Callable[[], object] | None = None,
    context: contextvars.Context | None = None,
) -> asyncio.Task[T]:
    """Runs a coroutine in the background.

    Its error goes to the log. Python alone shows it only when nobody
    holds the task any more, and that can be never.

    Args:
        work: What an `async def` returns, such as `watch()`.
        name: What the log calls it. Without one, the function gives its
            own name.
        after: How long to wait before it starts, in seconds or as a
            `datetime.timedelta`.
        check: Raises an error if no job may start now.
        context: The context variables that it sees, or those of now.

    Returns:
        The task. Hold it, and end it with `end_job`.

    Raises:
        RuntimeError: No event loop runs here.
        ValueError: This is no coroutine, or nobody can wait so long.
        Exception: What `check` raised.
    """
    _check_type(work)
    if name is None:
        name = getattr(work, "__qualname__", None)
    try:
        if check is not None:
            check()
        asyncio.get_running_loop()
        seconds = None if after is None else _find_seconds(after)
    except BaseException:
        work.close()  # Or Python warns that nobody waited for it.
        raise
    if seconds is None:
        task = asyncio.create_task(work, name=name, context=context)
    else:
        task = asyncio.create_task(
            _run_later(work, seconds), name=name, context=context
        )
        # The same, for a job that is cancelled before it starts.
        task.add_done_callback(lambda _: work.close())
    task.add_done_callback(_log_error)
    return task


async def end_job(task: asyncio.Task[Any], *, patience: float) -> None:
    """Cancels a job, and waits until it has cleaned up.

    Args:
        task: What `start_job` has returned.
        patience: The seconds that it gets for that. Then it is
            cancelled once more, and gets the same time again.

    Raises:
        TimeoutError: It still runs.
    """
    # A second cancel cuts off how the job cleans up. So it comes late,
    # but it comes also if nobody waits here then.
    loop = asyncio.get_running_loop()
    again = loop.call_later(patience, _cancel_again, task)
    task.add_done_callback(lambda _: again.cancel())
    end = loop.time() + 2 * patience
    is_cancelled = False
    while True:
        # A timeout that ends in the job looks like a cancel, but the
        # job goes on after it. So this looks again, and not in a rhythm
        # that the job could have too.
        if not (is_cancelled or task.cancelling()):
            is_cancelled = True
            task.cancel()
        beat = min(_BEAT, patience) * random.uniform(0, 2)
        _, running = await asyncio.wait([task], timeout=beat)
        if not running:
            return
        if loop.time() >= end:
            raise TimeoutError("It was cancelled twice, but still runs.")


def _check_type(work: object) -> None:
    """Refuses a function that nobody has called.

    Raises:
        ValueError: The text says what to write.
    """
    if not isinstance(work, Coroutine):
        name = callables.get_name(work)
        raise ValueError(
            f"{name} is no coroutine. Pass what an async def returns, with "
            "brackets, such as watch()."
        )


def _find_seconds(after: datetime.timedelta | float) -> float:
    """Returns how long to wait.

    Raises:
        ValueError: Nobody can wait so long.
    """
    seconds: object = after
    if isinstance(after, datetime.timedelta):
        seconds = after.total_seconds()
    if not isinstance(seconds, int | float):
        raise ValueError(
            "after= must be a number of seconds or a datetime.timedelta, but "
            f"it is {type(after).__name__}."
        )
    if not (math.isfinite(seconds) and seconds >= 0):
        raise ValueError(
            f"after= must be a time that comes, but it is {after!r}."
        )
    return seconds


async def _run_later[T](work: Coroutine[Any, Any, T], seconds: float) -> T:
    """Waits, and then does the work."""
    await asyncio.sleep(seconds)
    return await work


def _cancel_again(task: asyncio.Task[Any]) -> None:
    """Ends a job that waits for ever while it cleans up."""
    _log.warning(
        "The job %s did not clean up in time. It was cancelled once more.",
        task.get_name(),
    )
    task.cancel()


def _log_error(task: asyncio.Task[Any]) -> None:
    """Writes to the log why a job failed."""
    if task.cancelled():
        if not task.cancelling():
            _log.error(
                "The job %s ended, because it waited for something that "
                "somebody cancelled",
                task.get_name(),
            )
    elif error := task.exception():
        _log.error("The job %s failed", task.get_name(), exc_info=error)
