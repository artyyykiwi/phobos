"""Finds old messages, and deletes many of them."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable, Iterable
import contextlib
import datetime
import inspect
import itertools
from typing import TYPE_CHECKING, Final

from phobos import errors
from phobos.models.basics import snowflakes
from phobos.models.basics import unique

if TYPE_CHECKING:
    from phobos.models.calls import calls
    from phobos.models.messages import messages as messages_lib

_LARGEST_GROUP: Final = 100
"""The most messages that Discord deletes with one call."""

_OLDEST: Final = datetime.timedelta(days=14)
"""Discord deletes nothing older than this together with others."""

_MARGIN: Final = datetime.timedelta(hours=1)
"""The clock of this computer can be wrong, and reading takes time. One
message that is too old would make Discord refuse all the others.
"""

_UNKNOWN_MESSAGE: Final = 10_008
"""Discord's code for a message that is not there, or not any more."""


def check_number(most: object) -> None:
    """Refuses a number that could mean the whole channel.

    Raises:
        ValueError: This is no number of messages.
    """
    if not isinstance(most, int) or most < 0:
        raise ValueError(
            "purge needs a number of messages to look at, such as 100."
        )


def find_border() -> snowflakes.Snowflake:
    """Returns the first ID that is surely young enough."""
    now = datetime.datetime.now(datetime.UTC)
    return snowflakes.Snowflake.from_time(now - _OLDEST + _MARGIN)


def later(
    point: messages_lib.Message | int | datetime.datetime,
    border: snowflakes.Snowflake,
) -> int | datetime.datetime:
    """Returns where to begin, if older messages do not count.

    Raises:
        ValueError: A time has no time zone.
    """
    if isinstance(point, datetime.datetime):
        is_young = snowflakes.Snowflake.from_time(point) > border
        return point if is_young else border
    return max(unique.find_id(point), border)


async def collect(
    messages: AsyncGenerator[messages_lib.Message],
    check: Callable[[messages_lib.Message], bool] | None,
    border: snowflakes.Snowflake,
) -> list[messages_lib.Message]:
    """Reads messages, and returns those that may and should go.

    Raises:
        ValueError: `check` is an `async` function.
    """
    found: list[messages_lib.Message] = []
    async with contextlib.aclosing(messages):
        async for message in messages:
            if message.id < border:
                break  # The next ones are older still.
            if message.pinned or not message.type.is_deletable:
                continue
            if check is None or _ask(check, message):
                found.append(message)
    return found


async def delete(
    client: calls.ModelCalls,
    channel_id: int,
    message_ids: Iterable[int],
    *,
    reason: str | None,
) -> None:
    """Deletes messages in as few calls as possible.

    Args:
        client: What makes the calls.
        channel_id: The channel of all of them.
        message_ids: Which ones. The same ID can come twice.
        reason: The text for the server's audit log.
    """
    # The oldest goes first. If it is too old, Discord refuses the first
    # group, and not a later one, when many are gone already.
    ordered = sorted(set(message_ids))
    for group in itertools.batched(ordered, _LARGEST_GROUP):
        if len(group) > 1:
            await client.bulk_delete_messages(
                channel_id, messages=list(group), reason=reason
            )
        else:
            for message_id in group:
                await _delete_one(client, channel_id, message_id)


async def _delete_one(
    client: calls.ModelCalls, channel_id: int, message_id: int
) -> None:
    """Deletes one message, because Discord takes no group of one."""
    try:
        await client.delete_message(channel_id, message_id)
    except errors.NotFoundError as error:
        # In a group, one that is gone already is no mistake either.
        if error.code != _UNKNOWN_MESSAGE:
            raise


def _ask(
    check: Callable[[messages_lib.Message], object],
    message: messages_lib.Message,
) -> bool:
    """Asks `check` about one message.

    Raises:
        ValueError: It is an `async` function. What such a function
            returns always counts as yes, so every message would go.
    """
    answer = check(message)
    if inspect.isawaitable(answer):
        if inspect.iscoroutine(answer):
            answer.close()  # Or Python warns that nobody waited for it.
        raise ValueError(
            "The check of purge must be a normal function, without `async`."
        )
    return bool(answer)
