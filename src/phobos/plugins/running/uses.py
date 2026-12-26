"""Knows what people do with a plugin at this moment."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
import logging
from typing import Any

from phobos import errors
from phobos.plugins.running import turns as turns_lib

_log = logging.getLogger(__name__)


class Uses:
    """Every event, command and click that a plugin works on now.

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
        self._running: dict[asyncio.Timeout, asyncio.Task[Any] | None] = {}
        """A way to stop each one, and the task that it runs in."""

    @contextlib.asynccontextmanager
    async def track(self, _context: object = None, /) -> AsyncGenerator[None]:
        """Goes around one use, also as a hook around a command.

        Raises:
            errors.CheckFailedError: The plugin has just gone. This can
                happen while a hook of the bot takes its time.
        """
        if not self.is_open:
            raise errors.CheckFailedError(
                "This was just turned off. Please try again."
            )
        # The task may do other work later, so nobody may cancel it. A
        # timeout stops only what is inside.
        async with asyncio.timeout(None) as limit:
            self._running[limit] = asyncio.current_task()
            try:
                yield
            finally:
                self._running.pop(limit, None)
                self._turns.changed.set()

    async def gets_quiet(self, seconds: float) -> bool:
        """Waits until nothing runs, and returns whether that worked."""
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(seconds):
                while self._find_running():
                    self._turns.changed.clear()
                    await self._turns.changed.wait()
                return True
        return False

    async def finish(self, seconds: float) -> None:
        """Waits until nothing runs. What takes too long is stopped.

        Args:
            seconds: How long to wait. After a stop, everything gets the
                same time again to clean up.
        """
        if not await self.gets_quiet(seconds):
            await self.stop(seconds)

    async def stop(self, seconds: float) -> None:
        """Stops what runs, and waits until it has cleaned up.

        Args:
            seconds: How long to wait.
        """
        for limit, name in self._find_running().items():
            if turns_lib.cut_off(limit):
                _log.warning(
                    "%s in the plugin %r did not end in time. It was stopped.",
                    name,
                    self._owner,
                )
        if not await self.gets_quiet(seconds):
            for limit, name in self._find_running().items():
                _log.error(
                    "%s in the plugin %r was stopped, but still runs. "
                    "Nobody waits for it any longer.",
                    name,
                    self._owner,
                )
                del self._running[limit]

    def _find_running(self) -> dict[asyncio.Timeout, str]:
        """Returns what somebody must wait for, and its name."""
        return {
            limit: task.get_name() if task else "Something"
            for limit, task in self._running.items()
            if task not in self._turns.callers
        }
