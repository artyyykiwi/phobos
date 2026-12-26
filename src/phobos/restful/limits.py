"""How many calls Discord allows. Nothing here waits or has a clock.

The limit of a route comes from the headers of Discord's answers, never
from this code. Only the total for the whole bot is a fixed number.
"""

import collections
from collections.abc import Mapping
import math
from typing import Final, Self, override

import msgspec

TOTAL: Final = 50
"""Calls that a bot may make each second, all routes together."""

_SLACK: Final = 0.05
"""Two windows that end within so many seconds are the same one.

Discord does not promise the same number in every answer.
"""


class Headers(msgspec.Struct, frozen=True, kw_only=True):
    """What one answer says about the limit of its route."""

    name: str
    """Discord's name for the limit. Several routes may share one."""

    size: int
    left: int
    ends: float
    """When the limit starts again, by Discord's clock."""

    seconds: float
    """How long that is from now."""

    @classmethod
    def read(cls, headers: Mapping[str, str]) -> Self | None:
        """Reads the headers of an answer. Not every route has them."""
        try:
            return cls(
                name=headers["X-RateLimit-Bucket"],
                size=int(headers["X-RateLimit-Limit"]),
                left=int(headers["X-RateLimit-Remaining"]),
                ends=float(headers["X-RateLimit-Reset"]),
                seconds=float(headers["X-RateLimit-Reset-After"]),
            )
        except (KeyError, ValueError):
            return None


class Limit:
    """Says when the next call may start.

    This one has no limit of its own. It waits only after `block`.
    """

    def __init__(self) -> None:
        """Starts with no calls."""
        self._open = 0
        self._blocked_until = -math.inf

    def pause(self, now: float) -> float | None:
        """Returns how many seconds the next call has to wait.

        Returns:
            0 if it may start now. None if nobody can know before
            another call has ended.
        """
        if now < self._blocked_until:
            return self._blocked_until - now
        return self._pause(now)

    def _pause(self, now: float) -> float | None:
        """Does the same, without a thought for `block`."""
        return 0

    def start(self) -> None:
        """Counts a call that starts."""
        self._open += 1

    def finish(self, now: float) -> None:
        """Counts a call that ended, whether it worked or not."""
        self._open -= 1

    def block(self, until: float) -> None:
        """Holds everything back, because Discord refused a call."""
        self._blocked_until = max(self._blocked_until, until)


class RouteLimit(Limit):
    """The limit of one route, as Discord's answers describe it.

    Before the first answer nothing is known. Then one call goes ahead,
    and the others wait for what it learns.
    """

    def __init__(self) -> None:
        """Starts without knowing anything."""
        super().__init__()
        self._size: float = 1
        # The fewest free places that Discord named in this window. The
        # calls that are open now may need some of them.
        self._left = 0
        self._ends = -math.inf  # By Discord's clock.
        self._ends_at = -math.inf  # By ours.

    @override
    def _pause(self, now: float) -> float | None:
        if now < self._ends_at:
            return 0 if self._open < self._left else self._ends_at - now
        # All places are free again. Calls on their way may take some.
        return 0 if self._open < self._size else None

    def learn(self, news: Headers | None, now: float) -> None:
        """Reads the answer to a call.

        Args:
            news: The headers. None if a good answer had none, and that
                means that the route has no limit.
            now: The time when the answer came.
        """
        if news is None:
            if self._ends == -math.inf:
                self._size = math.inf
            return
        if news.ends < self._ends - _SLACK:
            return  # A newer answer has overtaken this one.
        is_new_window = news.ends > self._ends + _SLACK
        self._left = news.left if is_new_window else min(news.left, self._left)
        self._size = max(news.size, 1)
        self._ends = max(news.ends, self._ends)
        self._ends_at = now + news.seconds

    def lose(self) -> None:
        """Counts a call that Discord may have seen, or may not."""
        self._left -= 1

    def is_idle(self, now: float) -> bool:
        """Whether nothing would be lost by forgetting this limit."""
        return self._open == 0 and now >= max(
            self._ends_at, self._blocked_until
        )


class TotalLimit(Limit):
    """At most so many calls in any second.

    It is not enough to count the starts, because a slow network can
    deliver two groups of calls together. So a place is free again only
    one second after the answer. By then Discord has counted the call.
    """

    def __init__(self, size: int) -> None:
        """Starts with every place free."""
        super().__init__()
        self._size = size
        self._finished = collections.deque[float]()

    @override
    def _pause(self, now: float) -> float | None:
        while self._finished and self._finished[0] <= now - 1:
            self._finished.popleft()
        if self._open + len(self._finished) < self._size:
            return 0
        return self._finished[0] + 1 - now if self._finished else None

    @override
    def finish(self, now: float) -> None:
        super().finish(now)
        self._finished.append(now)
