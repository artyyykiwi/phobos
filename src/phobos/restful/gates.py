"""Makes calls wait for their limits, in the order they came."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
import http
import logging
import math
import time
from typing import Final

from phobos import errors
from phobos.restful import limits
from phobos.restful import responses
from phobos.restful import routes

_log = logging.getLogger(__name__)

_MANY: Final = 1_000
"""From this size on, the table forgets limits that are not in use."""

_LONG: Final = 1.0
"""From so many seconds on, a wait gets a line in the log."""

_TICK: Final = time.get_clock_info("monotonic").resolution
"""How many seconds the clock may be late.

On Windows it moves only every 16 ms before Python 3.13. A call that
left so much too early would break the limit.
"""


class Gate[L: limits.Limit]:
    """Lets calls through, one by one, as its limit allows."""

    def __init__(self, limit: L) -> None:
        """Starts with an empty queue."""
        self.limit = limit
        self.renew()

    def renew(self) -> None:
        """Makes a new queue, and keeps what the limit has learned."""
        self._queue = asyncio.Lock()  # First come, first served.
        self._finished = asyncio.Event()

    @contextlib.asynccontextmanager
    async def turn(
        self, route: routes.Route, deadline: float = math.inf
    ) -> AsyncGenerator[None]:
        """Waits for the turn of a call, which is the block itself.

        Args:
            route: The call.
            deadline: When the call must have started.

        Raises:
            errors.RateLimitedError: It cannot start before that.
        """
        left = deadline - time.monotonic()
        if left <= 0:
            # A time limit stops only somebody who has to wait.
            raise errors.RateLimitedError(
                str(route), seconds=1, text="Discord needed too long before"
            )
        try:
            async with (
                asyncio.timeout(None if left == math.inf else left),
                self._queue,
            ):
                await self._wait(route, deadline)
                self.limit.start()
        except TimeoutError:
            # Discord was not asked. Nobody knows how long the others in
            # the queue still need.
            raise errors.RateLimitedError(
                str(route), seconds=1, text="Too many calls wait already"
            ) from None
        try:
            yield
        finally:
            self.limit.finish(time.monotonic() + _TICK)
            self._finished.set()

    async def _wait(self, route: routes.Route, deadline: float) -> None:
        is_logged = False
        while (seconds := self.limit.pause(time.monotonic())) != 0:
            if seconds and time.monotonic() + seconds > deadline:
                raise errors.RateLimitedError(str(route), seconds=seconds)
            if seconds is not None and seconds >= _LONG and not is_logged:
                _log.info("%s waits %.1f s for its limit.", route, seconds)
                is_logged = True
            self._finished.clear()
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(seconds):
                    await self._finished.wait()


class Gates:
    """The gates of all routes, and the one for the total."""

    def __init__(self) -> None:
        """Starts without knowing any limit."""
        self._total = Gate(limits.TotalLimit(limits.TOTAL))
        # Answers to interactions do not count for the total. They share
        # one gate, because a gate for each one-time token would fill
        # the table. What Discord says about one token is not true for
        # another, so this gate learns nothing.
        self._answers = Gate(limits.Limit())
        self._names: dict[str, str] = {}  # Route key to Discord's name.
        self._gates: dict[tuple[str, str], Gate[limits.RouteLimit]] = {}
        self._enough = _MANY
        self._loop: asyncio.AbstractEventLoop | None = None

    def __len__(self) -> int:
        """Returns how many entries the table holds now."""
        return len(self._gates) + len(self._names)

    @contextlib.asynccontextmanager
    async def turn(
        self, route: routes.Route, deadline: float = math.inf
    ) -> AsyncGenerator[None]:
        """Waits for the turn of a call, which is the block itself.

        Before the block ends, tell `learn` or `lose` what came of it. A
        call that never left needs neither, and gives its place back.

        Args:
            route: The call.
            deadline: When the call must have started.

        Raises:
            errors.RateLimitedError: It cannot start before that.
        """
        self._follow_loop()
        if route.is_answer:
            async with self._answers.turn(route, deadline):
                yield
            return
        while True:
            gate = self._find(route)
            async with gate.turn(route, deadline):
                # Another call may have shown the real gate meanwhile.
                if gate is self._find(route):
                    async with self._total.turn(route, deadline):
                        yield
                    return

    def learn(self, route: routes.Route, response: responses.Response) -> None:
        """Reads what a response says about limits."""
        if route.is_answer:
            return
        news = limits.Headers.read(response.headers)
        # A wrong code is an ordinary answer, and anybody can send one.
        # Those who really log in must not wait in one line for that.
        is_ordinary = (
            route.is_for_token
            and response.status == http.HTTPStatus.BAD_REQUEST
        )
        if news is None and not (response.is_good or is_ordinary):
            self.lose(route)  # An error page does not name the limit.
            return
        gate = self._find(route)
        if news and self._names.get(route.key) != news.name:
            _log.debug("%s has the limit %s.", route.key, news.name)
            self._names[route.key] = news.name
            # Another route may have found the same limit before.
            gate = self._gates.setdefault((news.name, route.major), gate)
        gate.limit.learn(news, time.monotonic() + _TICK)

    def lose(self, route: routes.Route) -> None:
        """Notes that Discord may have counted a call, or may not."""
        if not route.is_answer:
            self._find(route).limit.lose()

    async def hold_back(
        self,
        route: routes.Route,
        wait: responses.Wait,
        deadline: float = math.inf,
    ) -> None:
        """Makes calls wait after a 429, for as long as Discord says.

        Args:
            route: The call.
            wait: What Discord said.
            deadline: When the call must have started.

        Raises:
            errors.RateLimitedError: It cannot start before that.
        """
        until = time.monotonic() + _TICK + wait.seconds
        if wait.scope is responses.Scope.ADDRESS:
            self._answers.limit.block(until)
        if wait.scope is not responses.Scope.ROUTE:
            self._total.limit.block(until)
        if not route.is_answer:
            self._find(route).limit.block(until)
        if until > deadline:
            raise errors.RateLimitedError(str(route), seconds=wait.seconds)
        if route.is_answer:
            # The loop also wakes up one tick early.
            await asyncio.sleep(wait.seconds + 2 * _TICK)

    def _follow_loop(self) -> None:
        """Lets a client work in one event loop after the other.

        A queue belongs to the first loop in which a call has waited.
        But the limits are the same in the next one.
        """
        loop = asyncio.get_running_loop()
        if loop is not self._loop:
            self._loop = loop
            self._total.renew()
            self._answers.renew()
            for gate in self._gates.values():
                gate.renew()

    def _find(self, route: routes.Route) -> Gate[limits.RouteLimit]:
        if len(self) >= self._enough:
            self._forget_idle()
        key = (self._names.get(route.key, route.key), route.major)
        if key not in self._gates:
            self._gates[key] = Gate(limits.RouteLimit())
        return self._gates[key]

    def _forget_idle(self) -> None:
        """Keeps the table small in a bot that runs for months."""
        now = time.monotonic()
        self._gates = {
            key: gate
            for key, gate in self._gates.items()
            if not gate.limit.is_idle(now)
        }
        used = {name for name, _ in self._gates}
        self._names = {
            key: name for key, name in self._names.items() if name in used
        }
        self._enough = max(_MANY, 2 * len(self))
