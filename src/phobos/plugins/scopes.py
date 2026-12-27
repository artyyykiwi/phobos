"""What a plugin uses to start things that end together with it."""

import asyncio
from collections.abc import Callable, Coroutine, Sequence
import contextlib
import logging
import random
from typing import Any, Final, Protocol, TypeGuard, overload, override

import msgspec

from phobos import commands as commands_lib
from phobos import components as components_lib
from phobos import errors
from phobos import events
from phobos import hooks as hooks_lib
from phobos import listeners
from phobos import models
from phobos import shared as shared_lib
from phobos import tasks
from phobos.plugins import holders
from phobos.plugins.running import cleaning
from phobos.plugins.running import turns as turns_lib
from phobos.plugins.running import uses as uses_lib

_log = logging.getLogger(__name__)

_BEAT: Final = 0.05
"""The seconds between two looks at a job that must end, on average."""


class Registries(msgspec.Struct, frozen=True, kw_only=True, eq=False):
    """Where the parts of a plugin go. A bot may have only some."""

    dispatcher: listeners.Dispatcher | None = None
    commands: commands_lib.CommandRegistry | None = None
    components: components_lib.ComponentRegistry | None = None


class Owner(Protocol):
    """What a scope must know about its plugin."""

    name: str
    checks: Sequence[hooks_lib.Check]
    hooks: Sequence[hooks_lib.Hook]

    def is_enabled(self, guild_id: int) -> bool:
        """Whether it works in this server."""
        ...


class Scope(holders.FeatureHolder):
    """Everything that one plugin has started.

    When the plugin unloads, new events, commands and clicks stay out.
    Those that run already get some seconds to finish, with their error
    functions and suggestions. Then the rest ends, the newest first: a
    timer or a job is cancelled, and what came in through `enter`
    closes.

    `on_load` gets the scope. You can keep it, and use it as long as the
    plugin is loaded.
    """

    def __init__(
        self,
        owner: Owner,
        registries: Registries,
        *,
        cleanup: cleaning.Cleanup,
        uses: uses_lib.Uses,
        patience: float,
    ) -> None:
        """Starts empty. The manager makes one for each loading.

        Args:
            owner: The plugin. Its checks and hooks go around each of
                its commands, also those that `on_load` has set.
            registries: Where everything goes.
            cleanup: Remembers how to undo it.
            uses: Counts what people do with it.
            patience: The seconds that a job gets for its end.
        """
        self._owner = owner
        self._registries = registries
        self._cleanup = cleanup
        self._uses = uses
        self._patience = patience

    @overload
    async def enter[T](
        self, opened: contextlib.AbstractAsyncContextManager[T]
    ) -> T: ...
    @overload
    async def enter[T](
        self, opened: contextlib.AbstractContextManager[T]
    ) -> T: ...
    async def enter(self, opened: Any) -> Any:
        """Opens something, and closes it when the plugin unloads.

        A few libraries must close in the task in which they opened. For
        them, use this only in `on_load`.

        Args:
            opened: What you would write after `async with` or `with`,
                such as `aiosqlite.connect("reports.db")` or a file.

        Returns:
            What you would get after `as`.

        Raises:
            errors.PluginError: The plugin is not loaded any more.
        """
        self._cleanup.check_open()
        name = _find_name(opened)
        stack = contextlib.AsyncExitStack()
        if _opens_async(opened):
            value = await stack.enter_async_context(opened)
        else:
            value = stack.enter_context(opened)

        async def close(failure: BaseException | None) -> None:
            if failure is None:
                await stack.aclose()
            else:
                trace = failure.__traceback__
                await stack.__aexit__(type(failure), failure, trace)

        try:
            self._cleanup.check_open()  # Opening can take long.
        except errors.PluginError as error:
            await close(error)
            raise
        self._cleanup.add_ending(name, close)
        return value

    def spawn[T](
        self, work: Coroutine[Any, Any, T], *, name: str | None = None
    ) -> asyncio.Task[T]:
        """Runs a job in the background, until the plugin unloads.

        Its error goes to the log, and stops nothing else. At the end it
        is cancelled. If its cleaning takes longer than the `patience`
        of the manager, it is cancelled once more.

        Args:
            work: What an `async def` returns, such as `self._watch()`.
            name: What the log calls it. Without one, the function gives
                its own name.

        Returns:
            The task. You need it only to cancel the job early.

        Raises:
            errors.PluginError: The plugin is not loaded any more.
        """
        try:
            self._cleanup.check_open()
        except errors.PluginError:
            work.close()  # Or Python warns that nobody waited for it.
            raise
        if name is None:
            name = getattr(work, "__qualname__", None)
        task = turns_lib.start_task(work, name=name)

        async def stop(_failure: BaseException | None) -> None:
            # A second cancel cuts off how the job cleans up. So it
            # comes late, but it comes also if nobody waits here then.
            loop = asyncio.get_running_loop()
            again = loop.call_later(self._patience, _cancel_again, task)
            task.add_done_callback(lambda _: again.cancel())
            end = loop.time() + 2 * self._patience
            is_cancelled = False
            while True:
                # A timeout that ends in the job looks like a cancel,
                # but the job goes on after it. So this looks again, and
                # not in a rhythm that the job could have too.
                if not (is_cancelled or task.cancelling()):
                    is_cancelled = True
                    task.cancel()
                beat = min(_BEAT, self._patience) * random.uniform(0, 2)
                _, running = await asyncio.wait([task], timeout=beat)
                if not running:
                    return
                if loop.time() >= end:
                    raise TimeoutError(
                        "It was cancelled twice, but still runs."
                    )

        forget = self._cleanup.add_ending(task.get_name(), stop)
        task.add_done_callback(_log_error)
        task.add_done_callback(lambda _: forget())
        return task

    @override
    def subscribe[E: events.Event](
        self, event_type: type[E], function: listeners.HandlerFunction[E]
    ) -> Callable[[], None]:
        self._cleanup.check_open()
        dispatcher = self._registries.dispatcher
        if dispatcher is None:
            raise _missing("hears events", "dispatcher")
        handler = _PluginHandler(
            event_type, function, is_enabled=self._is_enabled, uses=self._uses
        )
        return self._cleanup.add_remover(dispatcher.add(handler))

    @override
    def add(self, command: commands_lib.AnyCommand) -> Callable[[], None]:
        self._cleanup.check_open()
        registry = self._registries.commands
        if registry is None:
            raise _missing("has a command", "commands")
        return self._cleanup.add_remover(
            registry.add(
                command,
                checks=self._owner.checks,
                hooks=self._owner.hooks,
                is_enabled=self._is_enabled,
                tracker=self._uses,
            )
        )

    @override
    def add_component(
        self, component: components_lib.Component
    ) -> Callable[[], None]:
        self._cleanup.check_open()
        registry = self._registries.components
        if registry is None:
            raise _missing("has a button, a menu or a form", "components")
        return self._cleanup.add_remover(
            registry.add(
                component,
                checks=self._owner.checks,
                hooks=self._owner.hooks,
                is_enabled=self._is_enabled,
                tracker=self._uses,
            )
        )

    @override
    def add_timer(self, timer: tasks.Timer) -> Callable[[], None]:
        job = self.spawn(_keep_running(timer), name=timer.name)

        def stop() -> None:
            if not job.cancelling():
                job.cancel()

        return stop

    def _is_enabled(self, guild_id: int) -> bool:
        """Asks the plugin. After an error, nobody may see it."""
        try:
            answer = self._owner.is_enabled(guild_id)
            if answer not in {True, False}:
                raise errors.PluginError(
                    "is_enabled must return True or False, but it returned "
                    f"{type(answer).__name__}."
                )
        except Exception:  # Any code can be in there.
            _log.exception(
                "The plugin %r is off for this moment, because its "
                "is_enabled failed",
                self._owner.name,
            )
            return False
        return answer


class _PluginHandler(listeners.Handler):
    """A handler that rests where its plugin is turned off."""

    def __init__[E: events.Event](
        self,
        event_type: type[E],
        function: listeners.HandlerFunction[E],
        *,
        is_enabled: Callable[[int], bool],
        uses: uses_lib.Uses,
    ) -> None:
        super().__init__(event_type, function)
        self._is_enabled = is_enabled
        self._uses = uses

    @override
    async def run(
        self, event: events.Event, values: shared_lib.Values
    ) -> None:
        server = _find_server(event)
        if server and not self._is_enabled(server):
            return
        if not self._uses.is_open:
            return  # It unloads, or a reload changes the version.
        async with self._uses.track():
            await super().run(event, values)


def _opens_async(
    opened: object,
) -> TypeGuard[contextlib.AbstractAsyncContextManager[Any]]:
    """Whether this belongs after `async with`."""
    return isinstance(opened, contextlib.AbstractAsyncContextManager)


def _find_name(opened: object) -> str:
    """Returns the function that made this, or the name of its class."""
    # `contextlib` keeps the function with `yield` until it opens.
    function = getattr(opened, "func", None)
    name: str = getattr(function, "__name__", type(opened).__name__)
    return name


def _cancel_again(task: asyncio.Task[Any]) -> None:
    """Ends a job that waits for ever while it cleans up."""
    _log.warning(
        "The job %s did not clean up in time. It was cancelled once more.",
        task.get_name(),
    )
    task.cancel()


async def _keep_running(timer: tasks.Timer) -> None:
    """Starts a timer. A cancel stops it, and waits for its last run.

    A second cancel ends that one too.
    """
    timer.start()
    try:
        await timer.wait()
    finally:
        timer.stop()
        try:
            await timer.wait()
        except asyncio.CancelledError:
            timer.abort()
            await timer.wait()
            raise


def _find_server(event: events.Event) -> int | None:
    """Returns the ID of the server that an event is about."""
    if isinstance(event, models.Guild | events.GuildDelete):
        return event.id
    # Most events have this field. Your own events can have it too.
    server: int | None = getattr(event, "guild_id", None)
    return server


def _missing(what: str, name: str) -> errors.PluginError:
    """Builds an error about a registry that nobody passed in."""
    return errors.PluginError(
        f"It {what}, but there is no place for that. Create the manager with "
        f"PluginManager(app, {name}=...)."
    )


def _log_error(task: asyncio.Task[Any]) -> None:
    """Writes to the log why a job failed."""
    if task.cancelled():
        if not task.cancelling():
            _log.error(
                "The job %s ended, because it waited for something that "
                "somebody cancelled",
                task.get_name(),
            )
    elif error := task.exception():
        _log.error("The job %s failed", task.get_name(), exc_info=error)
