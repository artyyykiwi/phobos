"""Sends events to the handlers that want them."""

import asyncio
from collections.abc import Callable, Generator
import contextlib
import logging
from typing import override

from phobos import events
from phobos import shared as shared_lib
from phobos.listeners import handlers as handlers_lib
from phobos.listeners import streams
from phobos.listeners import subscribing

_log = logging.getLogger(__name__)


class Dispatcher(subscribing.Subscriber):
    """Knows all handlers, and runs them.

    Events can come from anywhere, not only from the Phobos gateway.
    """

    def __init__(self, *, shared: shared_lib.Values | None = None) -> None:
        """Starts without handlers.

        Args:
            shared: What handlers can ask for. Without it, the
                dispatcher has its own.
        """
        self.shared: shared_lib.Values = (
            shared_lib.Values() if shared is None else shared
        )
        self._handlers: dict[type, list[handlers_lib.Handler]] = {}
        # Python may drop a task that nobody keeps.
        self._running: set[asyncio.Task[None]] = set()

    @property
    def handlers(self) -> tuple[handlers_lib.Handler, ...]:
        """Every handler that listens now."""
        return tuple(each for some in self._handlers.values() for each in some)

    @override
    def subscribe[E: events.Event](
        self, event_type: type[E], function: handlers_lib.HandlerFunction[E]
    ) -> Callable[[], None]:
        return self.add(handlers_lib.Handler(event_type, function))

    def add(self, handler: handlers_lib.Handler) -> Callable[[], None]:
        """Adds a handler that is already an object.

        `subscribe` makes an ordinary one. Extend `Handler` for a kind
        of your own, for example one that skips some events.

        Args:
            handler: What runs for each event of its class.

        Returns:
            A function that removes it, as the one from `subscribe`.
        """
        listening = self._handlers.setdefault(handler.event_type, [])
        listening.append(handler)

        def remove() -> None:
            if handler in listening:
                listening.remove(handler)

        return remove

    def dispatch(self, event: events.Event) -> None:
        """Starts every handler of this event, and does not wait.

        Each one runs in its own task, so a slow handler never delays
        the next event. That also means that a later message can be
        answered first.
        """
        for kind in type(event).__mro__:
            # An eager task starts here, and it may add or remove some.
            for handler in tuple(self._handlers.get(kind, ())):
                task = asyncio.create_task(
                    self._run(handler, event), name=handler.name
                )
                self._running.add(task)
                task.add_done_callback(self._running.discard)

    async def finish(self, *, seconds: float = 5) -> None:
        """Waits until no handler runs. Stop the events first.

        This includes handlers that start in the meantime, for example
        after an event of your own.

        Args:
            seconds: How long to wait. Handlers that need longer are
                cancelled, and get the same time again to clean up.
        """
        for task in await self._wait(seconds):
            _log.warning(
                "%s needed more than %s seconds and was cancelled",
                task.get_name(),
                seconds,
            )
            task.cancel()
        for task in await self._wait(seconds):
            _log.error("%s was cancelled, but still runs", task.get_name())

    async def wait_for[E: events.Event](
        self,
        event_type: type[E],
        check: Callable[[E], bool] | None = None,
        *,
        seconds: float,
    ) -> E:
        """Waits for one event.

        Args:
            event_type: The event, or a group such as `MessageEvent`.
            check: Says whether an event is the right one. Without it,
                the first one is.
            seconds: How long to wait.

        Raises:
            TimeoutError: The event did not come in time.
        """
        async with asyncio.timeout(seconds):
            with self.stream(event_type) as stream:
                while True:
                    event = await anext(stream)
                    if check is None or check(event):
                        return event

    @contextlib.contextmanager
    def stream[E: events.Event](
        self, event_type: type[E]
    ) -> Generator[streams.Stream[E]]:
        """Collects events for an `async for`, until the block ends.

        Args:
            event_type: The event, or a group such as `MessageEvent`.
        """
        stream = streams.Stream[E]()
        remove = self.subscribe(event_type, stream.put)
        try:
            yield stream
        finally:
            remove()
            stream.close()

    def list_missing(self) -> list[str]:
        """Returns one sentence for each value that nobody shared.

        Look at this before the bot connects.
        """
        return [
            sentence
            for handler in self.handlers
            for sentence in self.shared.list_missing(
                handler.name, handler.needs
            )
        ]

    async def _wait(self, seconds: float) -> set[asyncio.Task[None]]:
        """Waits for the handlers, and returns those that still run."""
        # A handler may stop the bot. It must not wait for itself.
        own = {asyncio.current_task()}
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(seconds):
                while running := self._running - own:
                    await asyncio.wait(running)
        return self._running - own

    async def _run(
        self, handler: handlers_lib.Handler, event: events.Event
    ) -> None:
        """Runs one handler. Its error must not reach the others."""
        if handler not in self._handlers[handler.event_type]:
            return  # Someone removed it before it could start.
        try:
            await handler.run(event, self.shared)
        except (Exception, asyncio.CancelledError) as error:
            # A handler also ends this way when it waits for another
            # task and that one is cancelled. Then the handler failed.
            if isinstance(error, asyncio.CancelledError) and _must_stop():
                raise
            # The event stays out of the log, because it may be private.
            _log.exception(
                "%s failed on %s", handler.name, type(event).__name__
            )


def _must_stop() -> bool:
    """Whether someone cancelled the current task itself."""
    task = asyncio.current_task()
    return task is not None and task.cancelling() > 0
