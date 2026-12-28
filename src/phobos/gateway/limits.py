"""How long to wait. Nothing here sleeps, so it is easy to test."""

import collections
import random


class SendLimiter:
    """Allows only so many messages in any stretch of time.

    Discord counts for each connection, so each one has its own limiter.
    """

    def __init__(self, *, most: int = 110, seconds: float = 60.0) -> None:
        """Leaves ten of Discord's 120 places for heartbeats."""
        self._most = most
        self._seconds = seconds
        self._sent = collections.deque[float](maxlen=most)

    def wait(self, now: float, *, spare: int = 0) -> float:
        """Returns the seconds until the next message may go out.

        Args:
            now: The time.
            spare: How many places this message must leave for others
                that are more urgent.
        """
        allowed = self._most - spare
        if len(self._sent) < allowed:
            return 0.0
        return max(0.0, self._sent[-allowed] + self._seconds - now)

    def count(self, now: float) -> None:
        """Notes that a message goes out now."""
        self._sent.append(now)


class Backoff:
    """Waits longer, the more connections there were lately.

    Discord resets the bot's token after 1,000 new sessions in one day.
    So a connection counts until two minutes have made up for it. Only
    the time in which Discord accepted us or in which we waited does
    that. So there are about 720 connections a day at most.
    """

    def __init__(self, *, first: float = 1.0, forgive: float = 120.0) -> None:
        """Sets the numbers. A test may want shorter ones.

        Args:
            first: The longest wait after the first failure, in seconds.
            forgive: How many seconds make up for one connection.
        """
        self._first = first
        self._forgive = forgive
        self._recent = 1.0

    def after(self, lived: float) -> float:
        """Returns how long to wait before the next connection.

        Args:
            lived: How many seconds ago Discord accepted the client, or
                0 if it never did. Connecting alone proves nothing.
        """
        self._make_up(lived)
        # The random part keeps many bots from returning at one moment.
        wait = self._first * (2**self._recent - 1) * random.uniform(0.75, 1.0)
        self._make_up(wait)
        self._recent += 1
        return wait

    def _make_up(self, seconds: float) -> None:
        """Forgives as many connections as the time allows."""
        self._recent = max(0.0, self._recent - seconds / self._forgive)
