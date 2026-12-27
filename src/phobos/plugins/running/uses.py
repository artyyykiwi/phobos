"""Knows what people do with a plugin at this moment."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
import logging
from typing import Any

from phobos import errors
from phobos.plugins.running import turns as turns_lib

_log = logging.getLogger(__name__)

type _Limits = dict[asyncio.Timeout, asyncio.Task[Any] | None]
"""Ways to stop something, each with the task in which it runs."""


class Uses:
    """Every event, command and click that a plugin works on now.

    A command can have two parts. First comes its work, and `track` goes
    around that. After an error, the hooks of the bot end, and then the
    error function and the answer to the person follow. `hold` goes
    around all of it, because an error function may use a database too.

    Nobody waits for those that call the manager themselves, such as a
    command that reloads its own plugin.
    """

    def __init__(self, owner: str, turns: turns_lib.Turns) -> None:
        """Starts with nothing.

        Args:
            owner: The name of the plugin, for the log.
            turns: Who calls the manager.
        """
        self.is_open = True
        """Whether something new may start."""

        self._owner = owner
        self._turns = turns
        self._works: _Limits = {}
        self._held: _Limits = {}
        """What goes around a work that has begun."""

        self._early: _Limits = {}
        """What goes around a work that has not. Nobody waits for it."""

    @contextlib.asynccontextmanager
    async def track(self, _context: object = None, /) -> AsyncGenerator[None]:
        """Goes around one use, also as a hook around a command.

        Raises:
            errors.CheckFailedError: The plugin has just gone. This can
                happen while a hook of the bot takes its time.
            TimeoutError: `stop` has ended the block.
        """
        if not self.is_open:
            raise errors.CheckFailedError(
                "This was just turned off. Please try again."
            )
        task = asyncio.current_task()
        for outer in [each for each, by in self._early.items() if by is task]:
            self._held[outer] = self._early.pop(outer)
        # The task may do other work later, so nobody may cancel it. A
        # timeout stops only what is inside.
        async with asyncio.timeout(None) as limit:
            self._works[limit] = task
            try:
                yield
            finally:
                self._works.pop(limit, None)
                self._turns.changed.set()

    @contextlib.asynccontextmanager
    async def hold(self) -> AsyncGenerator[None]:
        """Goes around everything that belongs to one use.

        It counts from the moment in which `track` lets the work in.
        Before that, only hooks of the bot run. If `cut_off` ends the
        block, no error gets out, because the log says it already.
        """
        limit = asyncio.timeout(None)
        try:
            async with limit:
                self._early[limit] = asyncio.current_task()
                try:
                    yield
                finally:
                    self._early.pop(limit, None)
                    self._held.pop(limit, None)
                    self._turns.changed.set()
        except TimeoutError:
            if not limit.expired():
                raise

    async def gets_quiet(self, seconds: float) -> bool:
        """Waits until nothing runs, and returns whether that worked."""
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(seconds):
                while self._list_awaited(self._works | self._held):
                    self._turns.changed.clear()
                    await self._turns.changed.wait()
                return True
        return False

    async def finish(self, seconds: float) -> None:
        """Waits until nothing runs. What takes too long is stopped.

        Args:
            seconds: How long to wait. After a stop, everything gets the
                same time again to clean up, and a command also for its
                error function and its answer.
        """
        if not await self.gets_quiet(seconds):
            await self.stop(seconds)

    async def stop(self, seconds: float) -> None:
        """Stops each work, and waits until everything has ended.

        The error function of a command runs after that, so it is not
        stopped here. Only if it takes too long, `cut_off` follows.

        Args:
            seconds: How long to wait.
        """
        self._end(
            self._works,
            "%s in the plugin %r did not end in time. It was stopped.",
        )
        if not await self.gets_quiet(seconds):
            await self.cut_off(seconds)

    async def cut_off(self, seconds: float) -> None:
        """Stops the rest too, and then waits for nothing any longer.

        Args:
            seconds: How long the rest gets to clean up.
        """
        if self._list_awaited(self._held):
            self._end(
                self._held,
                "%s in the plugin %r needed too long to clean up, to deal "
                "with an error or to answer. It was cut off.",
            )
            await self.gets_quiet(seconds)
        left = self._list_awaited(self._works | self._held)
        for task in dict.fromkeys(left.values()):
            _log.error(
                "%s in the plugin %r was stopped, but still runs. "
                "Nobody waits for it any longer.",
                _name_of(task),
                self._owner,
            )
        for limit in left:
            self._works.pop(limit, None)
            self._held.pop(limit, None)

    def _end(self, limits: _Limits, text: str) -> None:
        """Ends some of the blocks, and says so in the log.

        Args:
            limits: Which ones. Those that end already stay as they are.
            text: What the log says about each one.
        """
        for limit, task in self._list_awaited(limits).items():
            if turns_lib.cut_off(limit):
                _log.warning(text, _name_of(task), self._owner)

    def _list_awaited(self, limits: _Limits) -> _Limits:
        """Leaves out those that call the manager at this moment."""
        return {
            limit: task
            for limit, task in limits.items()
            if task not in self._turns.callers
        }


def _name_of(task: asyncio.Task[Any] | None) -> str:
    """Returns what the log calls it."""
    return task.get_name() if task else "Something"
