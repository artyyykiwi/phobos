"""Keeps the token of a person fresh, although each one works once."""

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
import contextvars
import datetime
import logging
import time
from typing import (
    Any,
    Final,
    NamedTuple,
    Protocol,
    Self,
    TypeGuard,
    runtime_checkable,
)

from phobos import callables
from phobos import errors
from phobos import models

_log = logging.getLogger(__name__)

_EARLY: Final = datetime.timedelta(minutes=1)
"""So long before its end, a token counts as over."""

_LOOK_FOR: Final = 3.0
"""How many seconds to look for the token of another program.

When Discord refuses to renew, another program may have done it a moment
ago and is still saving.
"""

_LOOK_EVERY: Final = 0.2

_NEW: Final = datetime.timedelta(minutes=10)
"""A token that Discord refuses so soon is not too old."""

_PATIENCE: Final = 40.0
"""How many seconds the end of a client waits for what still runs.

One answer of Discord may take 30.
"""

_LAST: Final = 1.0
"""How many seconds something may take to stop after that."""

_MANY: Final = 1_000
"""How many renewed tokens a client remembers."""

type _Name = tuple[models.Secret, models.Secret | None]


class _Saving(NamedTuple):
    """What the code that runs inside `save` stores."""

    old: _Name
    fresh: models.AccessToken


# A `save` may ask Discord for the person, with its own store. That one
# still has the old token then, and must not renew and save it again.
_SAVING: Final = contextvars.ContextVar[_Saving | None](
    "phobos.oauth.saving", default=None
)


@runtime_checkable
class TokenStore(Protocol):
    """The place where your program keeps the token of one person.

    Both methods are `async def`. They may run after the web request has
    ended, so open the database in them, and do not use the connection
    of the request.
    """

    async def load(self) -> models.AccessToken | None:
        """Returns the token that is stored now, with all its fields.

        This runs before each call, so that a new login counts at once.
        Without `expires_at`, nobody knows when to renew the token. None
        means that there is no token, and then the person has to log in
        again.
        """
        ...

    async def save(self, token: models.AccessToken, /) -> object:
        """Stores a new token in the place of the old one.

        The old one is dead already. If there is no old one any more,
        do not make a new entry: somebody has deleted it. The same token
        can come more than once, when several requests need it at the
        same time.
        """
        ...


class Renewals:
    """The renewals of one client.

    Discord accepts a refresh token only once. So two callers with the
    same old token get the same new one, also when the second comes a
    little later or the first could not save it.
    """

    def __init__(
        self,
        ask: Callable[
            [models.AccessToken], Coroutine[Any, Any, models.AccessToken]
        ],
    ) -> None:
        """Starts without any.

        Args:
            ask: Asks Discord for a new token.
        """
        self._ask = ask
        self._asking: dict[_Name, asyncio.Task[models.AccessToken]] = {}
        self._known: dict[_Name, models.AccessToken] = {}
        self._refused: dict[_Name, _Refusal] = {}
        # Python may drop a task that nobody keeps.
        self._running: set[asyncio.Task[Any]] = set()

    async def renew(self, token: models.AccessToken) -> models.AccessToken:
        """Returns the token that follows this one.

        Raises:
            errors.LoginNeededError: Discord accepts it no longer.
            errors.TaskCancelledError: Somebody cancelled the renewal.
        """
        name = _name(token)
        while (fresh := self._known.get(name)) is not None:
            if not _ends_soon(fresh):
                return fresh
            # Nobody has saved that one, and it is over too by now.
            token, name = fresh, _name(fresh)
        if (refusal := self._refused.get(name)) is not None:
            raise refusal.write()
        task = self._asking.get(name)
        if task is None:
            task = self.start(self._ask_for(token))
            self._asking[name] = task
            task.add_done_callback(lambda _: self._asking.pop(name, None))
        return await self.wait(task)

    async def find_newest(
        self, token: models.AccessToken
    ) -> models.AccessToken:
        """Returns the last token that followed this one, if any.

        It asks Discord for nothing, but waits for a renewal that is on
        its way.
        """
        while True:
            name = _name(token)
            if (task := self._asking.get(name)) is not None:
                await asyncio.wait([task])
            if (fresh := self._known.get(name)) is None:
                return token
            token = fresh

    def get_time_to_look(self, token: models.AccessToken) -> float:
        """Says how long the token of another program may still come.

        Args:
            token: The one that Discord refused to renew.

        Returns:
            Some seconds, or less than 0 if that is over.
        """
        refusal = self._refused.get(_name(token))
        if refusal is None:
            return 0
        return refusal.at + _LOOK_FOR - time.monotonic()

    def start[T](self, work: Coroutine[Any, Any, T]) -> asyncio.Task[T]:
        """Starts something that must come to its end.

        The caller may go away, as when a visitor closes the page. The
        work goes on then.
        """
        task = asyncio.create_task(work)
        self._running.add(task)
        task.add_done_callback(self._forget)
        return task

    async def wait[T](self, task: asyncio.Task[T]) -> T:
        """Waits for the end of something that `start` started.

        Raises:
            errors.TaskCancelledError: Somebody else cancelled it.
        """
        if not task.done():
            # Unlike `await task`, this does not cancel the task when
            # the caller is cancelled.
            await asyncio.wait([task])
        if task.cancelled():
            raise errors.TaskCancelledError(
                "The renewal of a token was cancelled. Try the call again."
            )
        return task.result()

    async def finish(self) -> None:
        """Waits for everything that still runs, but not for ever."""
        until = time.monotonic() + _PATIENCE
        # What comes to its end may have started something new.
        while self._running and (left := until - time.monotonic()) > 0:
            await asyncio.wait([*self._running], timeout=left)
        if not self._running:
            return
        _log.error(
            "Not every renewed token could be saved in time. These people "
            "have to log in again."
        )
        for task in self._running:
            task.cancel()
        await asyncio.wait([*self._running], timeout=_LAST)

    async def _ask_for(self, token: models.AccessToken) -> models.AccessToken:
        try:
            fresh = await self._ask(token)
        except errors.LoginNeededError as error:
            _remember(self._refused, _name(token), _Refusal.read(error))
            raise
        if _name(fresh) != _name(token):
            _remember(self._known, _name(token), fresh)
        return fresh

    def _forget(self, task: asyncio.Task[Any]) -> None:
        self._running.discard(task)
        if not task.cancelled():
            # The caller may be gone, and then asyncio would complain
            # that nobody has read the error. The next call tries again.
            task.exception()


class Keeper:
    """Knows the token of one person, and renews it in time."""

    def __init__(
        self,
        store: TokenStore,
        renewals: Renewals,
        renew: Callable[[models.AccessToken], Awaitable[models.AccessToken]],
    ) -> None:
        """Prepares everything, but loads nothing yet.

        Args:
            store: Where the token is.
            renewals: The renewals of the client.
            renew: Gets the token that follows another one. It ends in
                `Renewals.renew`.

        Raises:
            errors.SignatureError: A method of the store is wrong.
        """
        _check_store(store)
        self._store = store
        self._renewals = renewals
        self._ask = renew
        self._work: asyncio.Task[models.AccessToken] | None = None

    async def get_token(self) -> models.Secret:
        """Returns the access token for the next call."""
        # The person may have logged in again since the last call.
        token = await self._load()
        if _ends_soon(token) and token.refresh_token is not None:
            token = await self._renew(token)
        return token.access_token

    async def replace_token(
        self, dead: models.Secret, /
    ) -> models.Secret | None:
        """Returns another token, because Discord refused one."""
        token = await self._load()
        if token.access_token == dead:
            # The next one after a new one would not work either, and
            # Discord blocks an address that keeps trying.
            if token.refresh_token is None or _is_new(token):
                return None
            token = await self._renew(token)
        return token.access_token

    async def _load(self) -> models.AccessToken:
        token = await self._store.load()
        if not _is_token(token):
            raise errors.LoginNeededError(
                "TokenStore.load",
                status=401,
                code=0,
                text="No token is stored for this person",
            )
        return token

    async def _renew(self, token: models.AccessToken) -> models.AccessToken:
        saving = _SAVING.get()
        if saving is not None and saving.old == _name(token):
            return saving.fresh
        if self._work is None:
            self._work = self._renewals.start(self._renew_and_save(token))
            self._work.add_done_callback(self._forget)
        return await self._renewals.wait(self._work)

    def _forget(self, _: asyncio.Task[models.AccessToken]) -> None:
        # Its error would hold on to the variables of the caller.
        self._work = None

    async def _renew_and_save(
        self, token: models.AccessToken
    ) -> models.AccessToken:
        try:
            fresh = await self._ask(token)
        except errors.LoginNeededError:
            found = await self._look_again(token)
            if found is None:
                raise
            return found
        # This task has its own context, so nobody else sees it.
        _SAVING.set(_Saving(_name(token), fresh))
        try:
            await self._store.save(fresh)
        except BaseException:
            _log.error(
                "A renewed token could not be saved. It is tried again with "
                "the next call for this person."
            )
            raise
        return fresh

    async def _look_again(
        self, token: models.AccessToken
    ) -> models.AccessToken | None:
        """Waits for a token that another program may have renewed."""
        while self._renewals.get_time_to_look(token) > 0:
            found = await self._load()
            if _name(found) != _name(token):
                return found
            await asyncio.sleep(_LOOK_EVERY)
        return None


class _Refusal(NamedTuple):
    """Why Discord does not renew a token.

    The error itself would hold on to every variable of the callers.
    """

    at: float
    status: int
    text: str

    @classmethod
    def read(cls, error: errors.LoginNeededError) -> Self:
        return cls(time.monotonic(), error.status, error.text)

    def write(self) -> errors.LoginNeededError:
        return errors.LoginNeededError(
            "POST /oauth2/token", status=self.status, code=0, text=self.text
        )


def _name(token: models.AccessToken) -> _Name:
    """Says which token this is.

    One of the two is not enough. Discord may keep the refresh token.
    """
    return token.access_token, token.refresh_token


def _remember[T](memory: dict[_Name, T], name: _Name, value: T) -> None:
    memory[name] = value
    if len(memory) > _MANY:
        del memory[next(iter(memory))]


def _is_token(stored: object) -> TypeGuard[models.AccessToken]:
    """Whether a store has returned a token, and not None.

    Raises:
        ValueError: It is something else, such as the JSON of a token.
    """
    if stored is None or isinstance(stored, models.AccessToken):
        return stored is not None
    kind = type(stored).__name__
    del stored  # It may have the token in it.
    raise ValueError(
        f"`load` returned a {kind}, and Phobos needs a models.AccessToken or "
        "None. If you store JSON, write "
        "`models.decode(raw, models.AccessToken)`."
    )


def _is_new(token: models.AccessToken) -> bool:
    if token.expires_at is None or token.expires_in is None:
        return False
    lifetime = datetime.timedelta(seconds=token.expires_in)
    started_at = token.expires_at - lifetime
    return datetime.datetime.now(datetime.UTC) - started_at < _NEW


def _ends_soon(token: models.AccessToken) -> bool:
    if token.expires_at is None:
        return False
    if token.expires_at.tzinfo is None:
        raise ValueError(
            "`expires_at` of the stored token has no time zone, so nobody "
            "knows when it ends. Many databases forget it. Write "
            "`expires_at.replace(tzinfo=datetime.UTC)` in `load`."
        )
    return token.expires_at - datetime.datetime.now(datetime.UTC) < _EARLY


def _check_store(store: TokenStore) -> None:
    """Finds a mistake now, and not when the first token ends in a week.

    Raises:
        errors.SignatureError: A method of the store is wrong.
    """
    for method, given in ((store.load, ()), (store.save, ("token",))):
        if problem := callables.find_waiting_problem(method, *given):
            raise errors.SignatureError(problem)
