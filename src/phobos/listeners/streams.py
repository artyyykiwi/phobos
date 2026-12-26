"""Events for an `async for`."""

import asyncio
from typing import Self

from phobos import events


class Stream[E: events.Event]:
    """Events in the order in which they came.

    They wait in memory until the loop takes them.
    """

    def __init__(self) -> None:
        """Starts empty."""
        self._waiting = asyncio.Queue[E | None]()

    async def put(self, event: E) -> None:
        """Adds an event. This is the handler of the stream."""
        self._waiting.put_nowait(event)

    def close(self) -> None:
        """Ends every loop, after the events that already came."""
        self._waiting.put_nowait(None)

    def __aiter__(self) -> Self:
        """Returns the stream itself."""
        return self

    async def __anext__(self) -> E:
        """Waits for the next event."""
        event = await self._waiting.get()
        if event is None:
            self.close()  # Another loop may wait for the end as well.
            raise StopAsyncIteration
        return event
