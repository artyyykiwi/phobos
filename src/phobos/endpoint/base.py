"""What every address does: it checks, starts the work, and waits."""

import abc
import asyncio
from collections.abc import Callable, Coroutine
import contextlib
import http
import logging
from typing import Any, ClassVar, Final, Self

from phobos import callables
from phobos import errors
from phobos import events
from phobos import models

_log = logging.getLogger(__name__)

PATIENCE: Final = 5.0
"""The seconds that handlers get to end by themselves."""


class Endpoint[E: events.Event](abc.ABC):
    """An address on a web server that belongs to Discord.

    It believes only what Discord has signed. It never waits for the
    handler, because Discord wants its answer within three seconds.
    """

    _subject: ClassVar[str]
    """What arrives here, for the log."""

    _loss: ClassVar[str]
    """What it means when a handler does not end."""

    def __init__(
        self,
        public_key: str,
        handler: Callable[[E], Coroutine[Any, Any, object]],
        *,
        rest: models.ModelCalls | None = None,
    ) -> None:
        """Reads the key, but starts nothing.

        Args:
            public_key: The public key of your application, from its
                page in the developer portal.
            handler: What deals with an event.
            rest: What the objects in an event use to act.

        Raises:
            ValueError: This cannot be a public key.
            errors.SignatureError: The handler is not an `async def`, or
                it does not take the event.
            ImportError: The package `pynacl` is missing.
        """
        # This loads PyNaCl, which comes with an extra. Nobody needs it
        # before there is an endpoint.
        from phobos.endpoint import keys  # noqa: PLC0415

        self._key = keys.PublicKey(public_key)
        if not callables.is_async(handler):
            raise errors.SignatureError(
                f"{handler!r} cannot handle {self._subject}. Write it with "
                "async def, so it can wait."
            )
        if problem := callables.find_problem(handler, "event"):
            raise errors.SignatureError(
                f"{getattr(handler, '__qualname__', handler)} cannot handle "
                f"{self._subject}, because {problem}"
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
                "Some handlers still run after the end of `async with "
                "%s(...)`: %d. Nobody waits for them any more.",
                type(self).__name__,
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
        return self._receive(body)

    @abc.abstractmethod
    def _receive(self, body: bytes) -> tuple[int, bytes]:
        """Reads what Discord has signed, and calls `_start` for it.

        Returns:
            The status and the body of the response.
        """

    def _start(self, event: E) -> None:
        """Starts the handler, and does not wait."""
        task = asyncio.create_task(self._run(event))
        self._running.add(task)
        task.add_done_callback(self._end)

    async def _run(self, event: E) -> None:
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
                "The handler of %s was cancelled, so %s. Either the event "
                "loop stopped, or the handler needed more than %g seconds "
                "after the end of `async with %s(...)`.",
                self._subject,
                self._loss,
                PATIENCE,
                type(self).__name__,
            )
        if not task.cancelled() and (error := task.exception()) is not None:
            # What people entered stays out, because it may be private.
            _log.error(
                "The handler of %s failed", self._subject, exc_info=error
            )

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
