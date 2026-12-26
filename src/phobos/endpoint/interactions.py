"""Takes interactions from a web server, and starts the work."""

import asyncio
from collections.abc import Callable, Coroutine
import contextlib
import http
import inspect
import logging
from typing import Any, Final, Self

from phobos import errors
from phobos import events
from phobos import models

_log = logging.getLogger(__name__)

type InteractionHandler = Callable[
    [events.InteractionCreate], Coroutine[Any, Any, object]
]
"""An `async def` that answers over REST, such as `registry.handle`."""

PATIENCE: Final = 5.0
"""The seconds that handlers get to end by themselves."""

_PONG: Final = models.encode({"type": 1})
_KNOWN: Final = tuple(models.InteractionType)


class Interaction(models.Model, frozen=True, kw_only=True):
    """What every interaction has, also a `PING` with nothing else."""

    type: models.InteractionType


class InteractionEndpoint:
    """The address where Discord sends what people do.

    It checks who sent a request, starts the handler, and says at once
    how to answer the request. The answer for the person goes out over
    REST, so the handler can take its time.

    The handler runs on in the event loop of the web server. Django has
    one that stays only with ASGI, not with WSGI.

    Stop the web server first, and then leave the `async with` block. It
    waits for the handlers that still run. Without a block, the end of
    the program cuts them off, and some web servers end so fast that not
    even the log knows about it.

    Example:
        async with InteractionEndpoint(key, registry.handle) as door:
            ...  # Your web server calls `door.handle` for each request.
    """

    def __init__(
        self,
        public_key: str,
        handler: InteractionHandler,
        *,
        rest: models.ModelCalls | None = None,
    ) -> None:
        """Reads the key, but starts nothing.

        Args:
            public_key: The public key of your application, from its
                page in the developer portal.
            handler: What deals with an interaction. One registry can
                do it with its `handle`. A bot with commands and buttons
                needs an `async def` that calls `handle` of both. Each
                one ignores what belongs to the other.
            rest: A `restful.RESTClient`. With it, the objects in an
                interaction can act, as in `event.member.ban()`.

        Raises:
            ValueError: This cannot be a public key.
            errors.SignatureError: The handler is not an `async def`.
            ImportError: The package `pynacl` is missing.
        """
        # This loads PyNaCl, which comes with an extra. Nobody needs it
        # before there is an endpoint.
        from phobos.endpoint import keys  # noqa: PLC0415

        self._key = keys.PublicKey(public_key)
        # An object can have an `async def __call__` instead.
        call = type(handler).__call__
        if not any(map(inspect.iscoroutinefunction, (handler, call))):
            raise errors.SignatureError(
                f"{handler!r} cannot handle interactions. Write it with async "
                "def, so it can wait."
            )
        self._handler = handler
        self._rest = rest
        # Python may drop a task that nobody keeps.
        self._running: set[asyncio.Task[None]] = set()

    async def __aenter__(self) -> Self:
        """Changes nothing. The end of the block is what counts."""
        return self

    async def __aexit__(self, *_: object) -> None:
        """Waits for the handlers that still run.

        After five seconds it cancels them, and they get the same time
        again to clean up.
        """
        for task in await self._wait():
            task.cancel()
        if left := await self._wait():
            _log.error(
                "Some handlers of interactions still run after the end of "
                "`async with InteractionEndpoint(...)`: %d. Nobody waits for "
                "them any more.",
                len(left),
            )

    async def handle(
        self, body: bytes, signature: str | None, timestamp: str | None
    ) -> tuple[int, bytes]:
        """Takes one request, and never waits for the handler.

        Args:
            body: The body as it came. JSON that was read and written
                again does not fit the signature.
            signature: The header `X-Signature-Ed25519`. If one of the
                two is missing, `None` and empty text are both fine.
            timestamp: The header `X-Signature-Timestamp`.

        Returns:
            The status and the body for your response. The content type
            is `application/json`.
        """
        # Nobody may look into the body before this.
        if not self._key.has_signed(
            body, signature=signature or "", timestamp=timestamp or ""
        ):
            # The request stays out of the log, because anyone can write
            # one. The access log of a web server has a line for it too.
            _log.info(
                "Phobos refused a request with a wrong signature. Discord "
                "sends some on purpose. If it refuses all, then the public "
                "key belongs to another application, or the web server "
                "changed the body."
            )
            return http.HTTPStatus.UNAUTHORIZED, b""
        try:
            kind = models.decode(body, Interaction).type
            if kind is models.InteractionType.PING:
                return http.HTTPStatus.OK, _PONG
            event = models.decode(
                body, events.InteractionCreate, client=self._rest
            )
        except errors.DecodeError as error:
            _log.error(
                "Phobos cannot read an interaction, so nobody answers it. %s",
                error,
            )
            return http.HTTPStatus.BAD_REQUEST, b""
        if kind not in _KNOWN:
            _log.warning(
                "Phobos does not know interactions of type %d. The handler "
                "gets this one, but it may not know them either.",
                kind,
            )
        task = asyncio.create_task(self._run(event))
        self._running.add(task)
        task.add_done_callback(self._end)
        return http.HTTPStatus.ACCEPTED, b""

    async def _run(self, event: events.InteractionCreate) -> None:
        """Runs the handler, and tells the two kinds of cancel apart."""
        try:
            await self._handler(event)
        except asyncio.CancelledError as error:
            task = asyncio.current_task()
            if task is None or task.cancelling():
                raise
            raise errors.TaskCancelledError(
                "The handler waited for a task that somebody cancelled."
            ) from error

    def _end(self, task: asyncio.Task[None]) -> None:
        """Forgets a task, and logs why the work may not be done."""
        self._running.discard(task)
        # A cancel can come before the task starts, and a handler can
        # hide one. This count knows about both.
        if task.cancelling():
            _log.warning(
                "The handler of an interaction was cancelled, so a person "
                "may get no answer. Either the event loop stopped, or the "
                "handler needed more than %g seconds after the end of "
                "`async with InteractionEndpoint(...)`.",
                PATIENCE,
            )
        if not task.cancelled() and (error := task.exception()) is not None:
            # What people entered stays out, because it may be private.
            _log.error("The handler of an interaction failed", exc_info=error)

    async def _wait(self) -> set[asyncio.Task[None]]:
        """Gives handlers some time, and returns those that still run.

        This includes handlers that start meanwhile.
        """
        # A command may stop the server. It must not wait for itself.
        own = {asyncio.current_task()}
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(PATIENCE):
                while running := self._running - own:
                    await asyncio.wait(running)
        return self._running - own
