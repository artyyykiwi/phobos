"""Shows that the bot is typing while it works."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
import contextlib
import logging
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from phobos.models.calls import calls

_log = logging.getLogger(__name__)

PAUSE: Final = 8.0
"""The seconds until it shows the sign again. It lasts for ten."""


@contextlib.asynccontextmanager
async def show(
    client: calls.ModelCalls, channel_id: int
) -> AsyncGenerator[None]:
    """Shows the sign until the work inside has ended.

    Args:
        client: What makes the calls.
        channel_id: Where people see it.
    """
    sign = asyncio.create_task(_repeat(client, channel_id))
    try:
        yield
    finally:
        sign.cancel()
        await asyncio.wait([sign])


async def _repeat(client: calls.ModelCalls, channel_id: int) -> None:
    """Shows the sign again and again. An error only goes to the log."""
    try:
        while True:
            await client.show_typing(channel_id)
            await asyncio.sleep(PAUSE)
    except Exception as error:  # `ModelCalls` can be any object.
        _log.warning("Phobos could not show that it types. %s", error)
