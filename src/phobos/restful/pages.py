"""Reads long lists, one page after the other."""

from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
import datetime
import math

import msgspec

from phobos import errors
from phobos import models
from phobos.restful import values


async def walk[Page, Item, Mark](
    read: Callable[[values.Maybe[Mark], int], Awaitable[Page]],
    items: Callable[[Page], Sequence[Item]],
    mark: Callable[[Item], Mark | None],
    *,
    size: int,
    most: int | None,
    start: values.Maybe[Mark] = msgspec.UNSET,
    least: int = 1,
    has_more: Callable[[Page], bool] | None = None,
) -> AsyncGenerator[Item]:
    """Reads a list, and asks for the next page only when it is needed.

    Args:
        read: Asks for one page: where it starts, and how long it is.
        items: What to take out of a page.
        mark: Where the page after this item starts.
        size: How much Discord returns at once.
        most: How much to read. Without it, everything.
        start: Where the first page starts, if Discord must know that.
        least: The smallest page that Discord allows.
        has_more: Whether there are more pages. Without it, a page that
            is not full is the last one.
    """
    left = math.inf if most is None else most
    while left > 0:
        wanted = max(least, int(min(left, size)))
        page = await read(start, wanted)
        found = items(page)
        for item in found[: int(min(left, wanted))]:
            yield item
        left -= len(found)
        is_full = has_more(page) if has_more else len(found) >= wanted
        if not found or not is_full:
            return
        last = mark(found[-1])
        # If the mark does not move, the same page comes again for ever.
        if last is None or last == start:
            raise errors.DecodeError(
                "Discord did not say where the next page starts, so the "
                "rest of the list is missing."
            )
        start = last


def when_archived(thread: models.Channel) -> datetime.datetime | None:
    """Returns when a thread was put away. Its list has this order."""
    metadata = thread.thread_metadata
    return metadata.archive_timestamp if metadata else None
