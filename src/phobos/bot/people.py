"""Asks for the people of every server, so that the cache has them."""

import asyncio
from collections.abc import Callable, Mapping
import itertools
import logging
from typing import Final, Protocol

from phobos import cache as cache_lib
from phobos import errors
from phobos import events
from phobos import models
from phobos.bot import jobs as jobs_lib

_log = logging.getLogger(__name__)

type _Answer = events.GuildMembersChunk | events.RateLimited

_MOST_TRIES: Final = 3
_PATIENCE: Final = 60.0
"""The seconds without a part of the answer after which it is lost."""


class Line(Protocol):
    """What it needs of one connection."""

    @property
    def is_connected(self) -> bool:
        """Whether Discord listens."""
        ...

    async def request_guild_members(
        self, guild_id: int, *, nonce: str | None = None
    ) -> None:
        """Asks for everybody. The answer comes as events."""
        ...


class _Question:
    """What came for one question."""

    def __init__(self, guild_id: int) -> None:
        """Remembers the server that it is about."""
        self.guild_id = guild_id
        self.answers = asyncio.Queue[_Answer | None]()
        """None means that nobody needs an answer any more."""


class MemberLoader:
    """Asks for one server after the other, once for each `GuildCreate`.

    The servers wait here and not in the line to Discord. So a new
    session, which brings all of them again, adds none twice, and a
    question of your own is not the last of a thousand.

    Each shard goes through its own servers. So one that is offline does
    not hold up the others.
    """

    def __init__(
        self,
        find_line: Callable[[int], Line],
        memory: cache_lib.Cache | None,
        jobs: jobs_lib.Jobs,
    ) -> None:
        """Remembers the parts. It asks for nobody yet.

        Args:
            find_line: Returns the connection that has a server.
            memory: Gets the answers, and knows which servers are there.
                Without one, or if it keeps no people, nobody asks.
            jobs: Runs what waits for the answers.
        """
        self._find_line = find_line
        self._servers = _find_servers(memory)
        self._jobs = jobs
        self._waiting: dict[Line, dict[int, None]] = {}
        """The servers of each connection whose turn comes later, the
        first one first."""

        self._running = set[Line]()
        """The connections that ask at this moment."""

        self._numbers = itertools.count(1)
        self._questions: dict[str | None, _Question] = {}
        """Those that are open, by their nonce."""

    def look(self, event: events.Event) -> None:
        """Takes every event, after the dispatcher has got it."""
        if self._servers is None:
            return
        if isinstance(event, events.GuildCreate):
            if not _has_everybody(event):
                # The cache hears of the server in a task that has not
                # started yet. Before that, nobody may look into it.
                asyncio.get_running_loop().call_soon(self._add, event.id)
        elif isinstance(event, events.GuildMembersChunk):
            self._take(event.nonce, event)
        elif isinstance(event, events.RateLimited) and event.metadata:
            self._take(event.metadata.nonce, event)

    def _add(self, guild_id: int) -> None:
        """Puts a server at the end of the line."""
        line = self._find_line(guild_id)
        self._waiting.setdefault(line, {})[guild_id] = None
        for question in self._questions.values():
            # The cache has just forgotten what came for it, and after a
            # lost session, the rest may never come.
            if question.guild_id == guild_id:
                question.answers.put_nowait(None)
        if line not in self._running:
            self._running.add(line)
            self._jobs.spawn(self._work(line), name="load_members", after=None)

    async def _work(self, line: Line) -> None:
        """Asks until no server of this connection waits any more."""
        waiting = self._waiting[line]
        try:
            while waiting:
                guild_id = next(iter(waiting))
                del waiting[guild_id]
                await self._load(line, guild_id)
        except (errors.GatewayClosedError, errors.NotConnectedError):
            pass  # The bot ends, and says itself why.
        finally:
            self._running.remove(line)

    async def _load(self, line: Line, guild_id: int) -> None:
        """Gets everybody in one server into the cache."""
        for _ in range(_MOST_TRIES):
            guild = self._servers.get(guild_id) if self._servers else None
            if (
                guild is None
                or guild.unavailable
                or guild_id in self._waiting[line]
            ):
                return  # If it came back, it has a new place in line.
            if await self._ask(line, guild_id):
                return
        _log.warning(
            "The cache does not know everybody in the server %d, because "
            "Discord did not send them",
            guild_id,
        )

    async def _ask(self, line: Line, guild_id: int) -> bool:
        """Asks once, and returns whether nobody has to ask again."""
        # Questions of your own have another nonce, or none.
        nonce = f"phobos-{next(self._numbers)}"
        question = self._questions[nonce] = _Question(guild_id)
        try:
            await line.request_guild_members(guild_id, nonce=nonce)
            while True:
                try:
                    async with asyncio.timeout(_PATIENCE):
                        answer = await question.answers.get()
                except TimeoutError:
                    if line.is_connected:
                        return False
                    continue  # The question still waits as well.
                if isinstance(answer, events.RateLimited):
                    await asyncio.sleep(answer.retry_after)
                    return False
                if answer is None or answer.is_last:
                    return True
        finally:
            del self._questions[nonce]

    def _take(self, nonce: str | None, answer: _Answer) -> None:
        """Gives an answer to the question that it belongs to."""
        if nonce in self._questions:
            self._questions[nonce].answers.put_nowait(answer)


def _find_servers(
    memory: cache_lib.Cache | None,
) -> Mapping[int, models.Guild] | None:
    """Returns the servers in a cache, if it keeps people as well."""
    if memory is None:
        return None
    try:
        _ = memory.members
    except errors.NotCachedError:
        return None
    return memory.guilds


def _has_everybody(event: events.GuildCreate) -> bool:
    """Whether a server came with all of its people."""
    count = event.member_count
    return count is not None and len(event.members) >= count
