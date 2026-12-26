"""Reads the messages of a channel, from both ends or the middle."""

from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
import datetime
from typing import Final, NamedTuple

import msgspec

from phobos import models
from phobos.restful import calls
from phobos.restful import pages
from phobos.restful import values

type Read = Callable[[calls.Query], Awaitable[list[models.Message]]]
"""Asks Discord for one page."""

_LARGEST_PAGE: Final = 100
"""The most messages that Discord returns at once."""


class _Stretch(NamedTuple):
    """The part of a page that belongs to the answer."""

    messages: Sequence[models.Message]
    has_more: bool


def walk(
    read: Read,
    *,
    before: int | datetime.datetime | None,
    after: int | datetime.datetime | None,
    most: int | None,
) -> AsyncGenerator[models.Message]:
    """Reads backwards, or forwards if it knows where to start.

    Raises:
        ValueError: A time has no time zone.
    """
    end = None if before is None else _find_id(before)
    if after is None:
        return _walk_back(read, end, most)
    start = _find_id(after)
    if isinstance(after, datetime.datetime) and start:
        # Discord leaves out the ID itself, and it belongs to the time.
        start -= 1
    if end is not None and end <= start + 1:
        most = 0  # No ID fits in there, so there is nothing to ask for.
    return _walk_forward(read, start, end, most)


async def look_around(
    read: Read, message_id: int, *, most: int
) -> list[models.Message]:
    """Reads one page with a message in the middle.

    Raises:
        ValueError: One page cannot hold so many.
    """
    if not 1 <= most <= _LARGEST_PAGE:
        raise ValueError(
            f"`most` is {most}, but `messages_around` returns from 1 to "
            f"{_LARGEST_PAGE} messages. `history` reads more, with `before` "
            "or `after`."
        )
    return await read({"around": message_id, "limit": most})


def _walk_back(
    read: Read, end: int | None, most: int | None
) -> AsyncGenerator[models.Message]:
    return pages.walk(
        lambda before, limit: read(values.given(limit=limit, before=before)),
        lambda messages: messages,
        lambda message: int(message.id),
        size=_LARGEST_PAGE,
        most=most,
        start=msgspec.UNSET if end is None else end,
    )


def _walk_forward(
    read: Read, start: int, end: int | None, most: int | None
) -> AsyncGenerator[models.Message]:
    async def read_stretch(after: models.Maybe[int], limit: int) -> _Stretch:
        page = await read(values.given(limit=limit, after=after))
        # Discord starts each page with the newest message, also here.
        messages = sorted(page, key=lambda message: message.id)
        wanted = [one for one in messages if end is None or one.id < end]
        return _Stretch(
            messages=wanted,
            # Discord takes only one end, so this must see the other.
            has_more=len(wanted) == limit and wanted[-1].id + 1 != end,
        )

    return pages.walk(
        read_stretch,
        lambda stretch: stretch.messages,
        lambda message: int(message.id),
        size=_LARGEST_PAGE,
        most=most,
        start=start,
        has_more=lambda stretch: stretch.has_more,
    )


def _find_id(point: int | datetime.datetime) -> int:
    if isinstance(point, datetime.datetime):
        return models.Snowflake.from_time(point)
    return point
