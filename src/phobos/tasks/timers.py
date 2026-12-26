"""Runs a function on a schedule."""

import asyncio
from collections.abc import Callable, Coroutine, Sequence
import datetime
import inspect
import logging
from typing import Any, Final

from phobos.tasks import schedules

_log = logging.getLogger(__name__)

# Someone may set the clock while a timer sleeps, or a laptop may sleep.
_LONGEST_NAP: Final = 60.0

type TimerFunction = Callable[[], Coroutine[Any, Any, object]]
"""An `async def` that needs nothing, such as a bound method."""


class Timer:
    """Calls one function on its schedule, until it is stopped.

    Two runs never overlap. When a run takes longer than the schedule
    allows, the moments that it missed are left out. An error is logged,
    and the schedule goes on. Only when the schedule itself fails, the
    timer ends.

    Example:
        timer = tasks.Timer(tasks.Every(minute), save)
        timer.start()
        ...
        timer.stop()
        await timer.wait()
    """

    def __init__(
        self,
        schedule: schedules.Schedule,
        function: TimerFunction,
        *,
        name: str | None = None,
    ) -> None:
        """Joins the two. Nothing runs before `start`.

        Args:
            schedule: When to run, such as `Every` or `Daily`.
            function: What to run.
            name: What the log calls it. Without one, the function gives
                its own name.

        Raises:
            ValueError: The function is not an `async def`, or it needs
                an argument.
        """
        check_is_async(function)
        self.schedule = schedule
        self.name = name or name_of(function)
        self._function = function
        # A run has a task of its own. A timeout inside it cancels that
        # task, and this must not look as if the timer was stopped.
        self._loop: asyncio.Task[None] | None = None
        self._run: asyncio.Task[None] | None = None
        # Both of them, and stopped ones that still clean up.
        self._tasks = set[asyncio.Task[None]]()
        try:
            # This runs nothing. It only shows whether the call fits.
            function().close()
        except TypeError as error:
            raise ValueError(
                f"A timer calls {self.name} without arguments, but {error}."
            ) from None

    @property
    def is_running(self) -> bool:
        """Whether it is started and nobody has stopped it."""
        loop = self._loop
        return loop is not None and not (loop.done() or loop.cancelling())

    def start(self) -> None:
        """Starts in the background. A second start does nothing."""
        if not self.is_running:
            self._run = None
            self._loop = self._spawn(self._repeat(tuple(self._tasks)))

    def stop(self) -> None:
        """Ends the timer, and cancels a run that is at work."""
        # A second cancel would cut off how the run cleans up. At the
        # end of a program, asyncio has cancelled both tasks already.
        if self.is_running:
            for task in (self._loop, self._run):
                if task is not None:
                    task.cancel()

    def abort(self) -> None:
        """Cancels everything, also a run that hangs after `stop`.

        `stop` lets a run clean up. This cuts that off.
        """
        for task in self._tasks:
            task.cancel()

    async def wait(self) -> None:
        """Waits until the timer has ended, with its last run."""
        # A run may stop its own timer. It must not wait for itself.
        if asyncio.current_task() not in self._tasks:
            while self._tasks:
                await asyncio.wait(self._tasks)

    def _spawn(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        """Starts a task that `wait` waits for."""
        task = asyncio.create_task(work, name=self.name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _repeat(self, earlier: Sequence[asyncio.Task[None]]) -> None:
        """Waits and calls, again and again."""
        if earlier:
            await asyncio.wait(earlier)
        try:
            moment = self.schedule.clock.now()
            while True:
                moment = await self._sleep(moment)
                self._run = self._spawn(self._call())
                await asyncio.wait([self._run])
        except Exception:
            _log.exception(
                "The timer %s has ended, because its schedule failed",
                self.name,
            )

    async def _sleep(self, last: datetime.datetime) -> datetime.datetime:
        """Waits for the next moment, and returns it."""
        clock = self.schedule.clock
        while True:
            now = clock.now()
            moment = self.schedule.next_after(now, last=last)
            left = (moment - now).total_seconds()
            await clock.sleep(min(left, _LONGEST_NAP))
            if clock.now() >= moment:
                return moment

    async def _call(self) -> None:
        """Runs the function once. Its error must not end the timer."""
        try:
            await self._function()
        except (Exception, asyncio.CancelledError) as error:
            # A run also ends this way when it waits for another task
            # and that one is cancelled. Then the run failed.
            if isinstance(error, asyncio.CancelledError) and _must_stop():
                raise
            _log.exception("The timer %s failed", self.name)


def check_is_async(function: object) -> None:
    """Refuses everything that is not an `async def`.

    Raises:
        ValueError: The text names the function.
    """
    if not inspect.iscoroutinefunction(function):
        raise ValueError(
            f"{name_of(function)} cannot be a timer. Write it with async def."
        )


def name_of(function: object) -> str:
    """Returns a short name for the log."""
    name: str = getattr(function, "__qualname__", repr(function))
    # Python writes `test_it.<locals>.Reports.remind` here.
    return name.rpartition("<locals>.")[2]


def _must_stop() -> bool:
    """Whether someone cancelled the current task itself."""
    task = asyncio.current_task()
    return task is not None and task.cancelling() > 0
