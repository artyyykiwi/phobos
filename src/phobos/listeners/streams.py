"""Events for an `async for`."""

import asyncio
from collections.abc import Callable
from typing import Self

from phobos import events


class Stream[E: events.Event]:
    """Events in the order in which they came.

    They wait in memory until the loop takes them.
    """

    def __init__(self, fits: Callable[[E], bool] | None = None) -> None:
        """Starts empty.

        Args:
            fits: Says which events come in. Its error goes to the loop,
                because the loop has chosen it. Without it, all do.
        """
        self._fits = fits
        self._waiting = asyncio.Queue[E | Exception | None]()

    async def put(self, event: E) -> None:
        """Adds an event. This is the handler of the stream."""
        try:
            if self._fits is None or self._fits(event):
                self._waiting.put_nowait(event)
        except Exception as error:  # Any code can be in there.
            self._waiting.put_nowait(error)

    def close(self) -> None:
        """Ends every loop, after the events that already came."""
        self._waiting.put_nowait(None)

    def __aiter__(self) -> Self:
        """Returns the stream itself."""
        return self

    async def __anext__(self) -> E:
        """Waits for the next event.

        Raises:
            Exception: What the function that chooses events raised.
        """
        event = await self._waiting.get()
        if isinstance(event, Exception):
            raise event
        if event is None:
            self.close()  # Another loop may wait for the end as well.
            raise StopAsyncIteration
        return event
