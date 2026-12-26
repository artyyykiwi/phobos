"""Takes the events that Discord sends to a web server."""

from collections.abc import Callable, Coroutine
import http
import logging
from typing import Any, Final, Protocol, override, runtime_checkable

import msgspec

from phobos import callables
from phobos import errors
from phobos import events
from phobos import models
from phobos.endpoint import base

_log = logging.getLogger(__name__)

type WebhookEventHandler = Callable[
    [events.Event], Coroutine[Any, Any, object]
]
"""An `async def` that gets every event."""

_PING: Final = 0
"""An interaction has another number for this."""

_DONE: Final = (http.HTTPStatus.NO_CONTENT, b"")


@runtime_checkable
class EventDispatcher(Protocol):
    """Gives events to many handlers, as `listeners.Dispatcher` does."""

    def dispatch(self, event: events.Event) -> None:
        """Starts the handlers of an event, and does not wait."""
        ...


class WebhookEvent(models.Model, frozen=True, kw_only=True):
    """One event, with its data as it came."""

    type: str
    data: msgspec.Raw = msgspec.Raw(b"{}")


class WebhookPayload(models.Model, frozen=True, kw_only=True):
    """What Discord sends: an event, or a `PING` without one."""

    type: int
    event: WebhookEvent | None = None


class WebhookEventEndpoint(base.Endpoint[events.Event]):
    """The address where Discord sends events, such as a new purchase.

    `events.WEBHOOK_KINDS` lists them. Choose yours in the developer
    portal, on the page Webhooks of your application. The address there
    is not the one for interactions, so a bot with both has two.

    It checks who sent a request, answers at once, and starts the
    handler. Discord wants that answer within three seconds. If none
    arrives, it sends the event again for up to ten minutes. So expect
    this:

    - An event can come twice, for example when an answer got lost. Do
      the work so that a second time changes nothing: save a purchase
      under its ID, and do not count it.
    - An event can come late, and after a newer one. Discord writes the
      time beside the event, and Phobos does not pass it on. If you need
      the latest state of a thing, ask Discord for it.
    - If the bot has a gateway too, that one also brings the events
      about purchases. A handler on the dispatcher of the bot can then
      run once for each way.
    - If your handler fails, Discord does not know that. The log has the
      error, and the event does not come again.

    An event that this version does not know is an `UnknownEvent`.

    Stop the web server first, and then leave the `async with` block. It
    waits for the handler. The handlers of a dispatcher belong to that
    dispatcher, so wait for them with its `finish`.

    Example:
        async with WebhookEventEndpoint(key, dispatcher) as door:
            ...  # Your web server calls `door.handle` for each request.
        await dispatcher.finish()
    """

    _subject = "a webhook event"
    _loss = "its work may not be done"

    def __init__(
        self,
        public_key: str,
        handler: WebhookEventHandler | EventDispatcher,
        *,
        rest: models.ModelCalls | None = None,
    ) -> None:
        """Reads the key, but starts nothing.

        Args:
            public_key: The public key of your application, from its
                page in the developer portal.
            handler: What gets the events: an `async def`, or a
                `listeners.Dispatcher`. It can be the one of a bot.
            rest: A `restful.RESTClient`. With it, the objects in an
                event can act, as in `event.guild.fetch_channels()`.

        Raises:
            ValueError: This cannot be a public key.
            errors.SignatureError: The handler is not an `async def`, or
                it does not take the event.
            ImportError: The package `pynacl` is missing.
        """
        # A class has the method too, but it needs an object.
        if isinstance(handler, EventDispatcher) and not isinstance(
            handler, type
        ):
            handler = _pass_on_to(handler)
        super().__init__(public_key, handler, rest=rest)

    @override
    def _receive(self, body: bytes) -> tuple[int, bytes]:
        try:
            payload = models.decode(body, WebhookPayload)
        except errors.DecodeError as error:
            _log.error("Phobos cannot read a webhook event. %s", error)
            return http.HTTPStatus.BAD_REQUEST, b""
        if payload.type == _PING:
            return _DONE
        if payload.event is None:
            _log.error(
                "Phobos got a request without an event. If it is an "
                "interaction, then this address stands in the wrong field "
                "of the developer portal, or it needs InteractionEndpoint."
            )
            return http.HTTPStatus.BAD_REQUEST, b""
        try:
            event = events.decode(
                payload.event.type, payload.event.data, client=self._rest
            )
        except errors.DecodeError as error:
            # A refusal would bring back the same event, and after too
            # many of them Discord stops sending all others.
            _log.error(
                "Phobos cannot read a webhook event, so nobody hears it. %s",
                error,
            )
            return _DONE
        self._start(event)
        return _DONE


def _pass_on_to(dispatcher: EventDispatcher) -> WebhookEventHandler:
    """Returns an `async def` that hands every event over.

    Raises:
        errors.SignatureError: This dispatcher would lose them all.
    """
    name = f"{type(dispatcher).__name__}.dispatch"
    if callables.is_async(dispatcher.dispatch):
        raise errors.SignatureError(
            f"{name}: nobody waits for it here. Write it without async, or "
            "give the endpoint this method itself, and not its object."
        )
    if problem := callables.find_problem(dispatcher.dispatch, "event"):
        raise errors.SignatureError(f"{name}: {problem}")

    async def pass_on(event: events.Event) -> None:
        dispatcher.dispatch(event)

    return pass_on
