"""Runs a call on its own event loop, in its own thread.

Sound must leave every 20 ms, and the user's loop can be busy for longer
than that.
"""

import asyncio
from collections.abc import Callable, Coroutine
import contextlib
import threading
from typing import Any


class Loop:
    """An event loop that code in another thread can reach."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        """Takes the loop."""
        self._loop = loop

    def call[*Args](
        self, function: Callable[[*Args], object], *args: *Args
    ) -> None:
        """Runs a function there soon. A closed loop ignores it."""
        with contextlib.suppress(RuntimeError):
            self._loop.call_soon_threadsafe(function, *args)


class LoopThread(Loop):
    """A new event loop that does one piece of work, and then ends."""

    def __init__(self, work: Coroutine[Any, Any, None]) -> None:
        """Starts at once."""
        super().__init__(asyncio.new_event_loop())
        self._task = self._loop.create_task(work)
        self._starter = Loop(asyncio.get_running_loop())
        self._ended = asyncio.Event()
        self._thread = threading.Thread(
            target=self._run, name="phobos-voice", daemon=True
        )
        self._thread.start()

    async def stop(self) -> None:
        """Cancels the work and waits until the thread is gone.

        A cancel meanwhile means that nobody has time for a goodbye. The
        thread then ends a moment later.
        """
        self.call(self._task.cancel)
        try:
            await self._ended.wait()
        except asyncio.CancelledError:
            self.call(self._task.cancel)
            raise
        self._thread.join()  # It has nothing left to do.

    def _run(self) -> None:
        """Does the work. This is what the thread runs."""
        try:
            with contextlib.suppress(asyncio.CancelledError):
                self._loop.run_until_complete(self._task)
        finally:
            # `asyncio.run` would also wait for a search for an address
            # that nobody needs any more, and that can take long.
            self._loop.run_until_complete(self._loop.shutdown_asyncgens())
            self._loop.close()
            self._starter.call(self._ended.set)
