"""Finds out when a connection is dead but looks alive."""

import asyncio
from collections.abc import Awaitable, Callable
import random


class Heartbeat:
    """Beats on time and wants an answer to every beat."""

    def __init__(self, beat: Callable[[], Awaitable[None]]) -> None:
        """Takes the function that sends one beat."""
        self._beat = beat
        self._is_answered = True

    def answer(self) -> None:
        """Notes that Discord answered."""
        self._is_answered = True

    async def run(self, interval: float) -> None:
        """Beats every `interval` seconds until an answer is missing."""
        # Discord asks for a random first wait, so that not all bots
        # beat together after an outage.
        await asyncio.sleep(interval * random.random())
        while self._is_answered:
            self._is_answered = False
            await self._beat()
            await asyncio.sleep(interval)
