"""Takes interactions from a web server, and starts the work."""

from collections.abc import Callable, Coroutine
import http
import logging
from typing import Any, Final, override

from phobos import errors
from phobos import events
from phobos import models
from phobos.endpoint import base

_log = logging.getLogger(__name__)

type InteractionHandler = Callable[
    [events.InteractionCreate], Coroutine[Any, Any, object]
]
"""An `async def` that answers over REST, such as `registry.handle`."""

_PONG: Final = models.encode({"type": 1})
_KNOWN: Final = tuple(models.InteractionType)


class Interaction(models.Model, frozen=True, kw_only=True):
    """What every interaction has, also a `PING` with nothing else."""

    type: models.InteractionType


class InteractionEndpoint(base.Endpoint[events.InteractionCreate]):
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

    _subject = "an interaction"
    _loss = "a person may get no answer"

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
            errors.SignatureError: The handler is not an `async def`, or
                it does not take the event.
            ImportError: The package `pynacl` is missing.
        """
        super().__init__(public_key, handler, rest=rest)

    @override
    def _receive(self, body: bytes) -> tuple[int, bytes]:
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
        self._start(event)
        return http.HTTPStatus.ACCEPTED, b""
