"""Looks how often a bot may still start today."""

import asyncio
import logging
from typing import Final

from phobos import errors
from phobos import models
from phobos import restful

_log = logging.getLogger(__name__)

_KEPT: Final = 10
"""How many sessions the bot never uses for a start.

Discord resets the token as soon as the last one is gone. And a bot that
runs needs a new one when Discord has forgotten its session.
"""

_FEW: Final = 0.2
"""The part of the sessions of a day that is a reason to worry."""

_SECONDS: Final = 10.0
"""How long the start waits for the answer."""

_MOST_MINUTES: Final = 90
"""From here on, people count in hours."""


class SessionLimit:
    """Stops a bot whose next start could cost it its token.

    While a bot runs, the gateway takes care that it does not connect
    too often. But a program that crashes and starts again all the time
    knows nothing about the starts before. Only Discord counts them.
    """

    def __init__(self, rest: restful.RESTClient, *, connections: int) -> None:
        """Asks nothing yet.

        Args:
            rest: Asks Discord.
            connections: How many sessions the bot starts here. Each
                shard has one.
        """
        self._rest = rest
        self._connections = connections

    async def check(self) -> None:
        """Asks Discord, and warns when only a few sessions are left.

        If Discord does not say it, the bot starts anyway.

        Raises:
            errors.StartError: There are not enough of them.
        """
        limit = await self._ask()
        if limit is None or limit.remaining is None:
            return
        after = limit.remaining - self._connections
        if after < _KEPT:
            raise errors.StartError([self._explain(limit)])
        if limit.total is not None and after < limit.total * _FEW:
            _log.warning(
                "Before this start, the bot had %s new sessions left for "
                "today. When they are gone, Discord resets its token. Does "
                "it crash and start again all the time? They come back %s.",
                _count(limit),
                _describe_wait(limit.reset_after),
            )

    async def _ask(self) -> models.SessionStartLimit | None:
        """Returns the numbers, or `None` if nobody knows them."""
        try:
            async with asyncio.timeout(_SECONDS):
                known = await self._rest.get_gateway_bot()
        except (TimeoutError, errors.PhobosError) as error:
            _log.info(
                "Discord did not say how often the bot may still start "
                "today, so it starts anyway. %s",
                str(error) or "The answer took too long.",
            )
            return None
        return known.session_start_limit

    def _explain(self, limit: models.SessionStartLimit) -> str:
        """Says why the bot stays away, and what to do."""
        return (
            f"The bot has {_count(limit)} new sessions left for today, and "
            f"this start needs {self._connections} more. When they are gone, "
            f"Discord resets its token, so Phobos keeps {_KEPT} of them. They "
            f"come back {_describe_wait(limit.reset_after)}. Most often, "
            "something starts the bot again after each crash. Look for the "
            "first error in the log."
        )


def _count(limit: models.SessionStartLimit) -> str:
    """Says how many are left, and of how many."""
    if limit.total is None:
        return str(limit.remaining)
    return f"{limit.remaining} of {limit.total}"


def _describe_wait(milliseconds: int | None) -> str:
    """Says when the sessions come back."""
    if milliseconds is None:
        return "within a day"
    minutes = max(1, round(milliseconds / 60_000))
    if minutes < _MOST_MINUTES:
        return f"in about {minutes} minute{'s' if minutes > 1 else ''}"
    return f"in about {round(minutes / 60)} hours"
