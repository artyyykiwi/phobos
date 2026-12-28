"""One plugin, from its loading to its end."""

import asyncio
import logging
from typing import Any

from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import tasks
from phobos.plugins import base
from phobos.plugins import scopes
from phobos.plugins import timers
from phobos.plugins.loading import mistakes
from phobos.plugins.running import cleaning
from phobos.plugins.running import turns as turns_lib
from phobos.plugins.running import uses as uses_lib

_log = logging.getLogger(__name__)


class LoadedPlugin:
    """A plugin, its scope, and the task in which both live.

    One task opens everything and closes it again. Some libraries insist
    on that. It also means that a cancel cannot cut the cleaning short.
    """

    def __init__(
        self,
        plugin: base.Plugin,
        registries: scopes.Registries,
        *,
        file: str | None,
        patience: float,
        turns: turns_lib.Turns,
    ) -> None:
        """Prepares one loading. Nothing runs before `start`.

        Args:
            plugin: The plugin, after `validate`.
            registries: Where its parts go.
            file: The dotted name of its file, if it has one.
            patience: The seconds that running work gets at the end.
            turns: Who calls the manager.
        """
        self.plugin = plugin
        self.name = plugin.name
        self.needs = tuple(plugin.needs)
        self.file = file
        self.is_loading = True
        """Whether its own code still opens what it needs."""

        self.mark = object()
        """Marks the plugin's own code while it loads or unloads."""

        self._patience = patience
        self._uses = uses_lib.Uses(self.name, turns)
        self._cleanup = cleaning.Cleanup(self.name)
        self._scope = scopes.Scope(
            plugin,
            registries,
            cleanup=self._cleanup,
            uses=self._uses,
            patience=patience,
        )
        self._must_end = asyncio.Event()
        self._home: asyncio.Task[None] | None = None

    @property
    def has_ended(self) -> bool:
        """Whether its task is over, for example with its event loop."""
        return self._home is not None and self._home.done()

    def lives_in(self, task: asyncio.Task[Any]) -> bool:
        """Whether this task opens everything, and closes it again."""
        return task is self._home

    async def start(self) -> None:
        """Loads the plugin. After an error, nothing of it is left.

        Raises:
            Exception: What went wrong.
        """
        ready = asyncio.get_running_loop().create_future()
        home = self._home = turns_lib.start_task(
            self._live(ready),
            name=f"The plugin {self.name!r}",
            mark=self.mark,
        )
        try:
            await asyncio.wait(
                {home, ready}, return_when=asyncio.FIRST_COMPLETED
            )
        except asyncio.CancelledError as cancel:
            # If the plugin swallows the cancel, it ends all the same.
            self._must_end.set()
            home.cancel()
            await self._outlast(home, cancel)
        if home.done():
            await interactions.perform(home)

    async def hand_over(self, new: base.Plugin) -> None:
        """Gives the state to a new version, when nobody uses this one.

        After it, nobody can use it any more. After an error, they can.

        Raises:
            errors.PluginError: The state does not fit.
        """
        _log.debug("Waiting until nobody uses the plugin %r", self.name)
        try:
            # In a quiet moment, nobody misses anything. If none comes,
            # the entrance closes before the last ones have finished.
            await self._uses.gets_quiet(self._patience)
            self._uses.is_open = False
            await self._uses.finish(self._patience)
            with mistakes.explained(
                f"{self.name!r} could not hand over its state. ",
                after=" To start without it, unload the plugin and load its "
                "file.",
            ):
                state = self.plugin.save()
                if state is not None:
                    new.restore(state)
        except BaseException:
            self._uses.is_open = True
            raise

    async def stop(self) -> None:
        """Unloads the plugin, and waits until nothing is left.

        Every error goes to the log. A cancel ends the step that waits
        at that moment, and comes back when all is done. From then on, a
        step that takes longer than `patience` ends in the same way.
        """
        self._must_end.set()
        if self._home is not None:
            await self._outlast(self._home)

    async def _outlast(
        self,
        home: asyncio.Task[None],
        cancel: asyncio.CancelledError | None = None,
    ) -> None:
        """Waits for the end of the task, and passes every cancel on.

        Args:
            home: The task.
            cancel: The one that the task has got already.
        """
        while not home.done():
            seconds = None if cancel is None else self._patience
            try:
                await asyncio.wait({home}, timeout=seconds)
            except asyncio.CancelledError as error:
                cancel = error
            if not home.done():
                home.cancel()
        if not home.cancelled() and (failure := home.exception()):
            _log.error("The plugin %r failed", self.name, exc_info=failure)
        if cancel is not None:
            raise cancel

    async def _live(self, ready: asyncio.Future[None]) -> None:
        """Opens everything, waits for the end, and closes it again."""
        failure: BaseException | None = None
        try:
            with self.plugin.collected_parts.in_use():
                try:
                    await self._open()
                finally:
                    self.is_loading = False
                ready.set_result(None)
                await self._must_end.wait()
        except BaseException as error:
            failure = error
            raise
        finally:
            self._cleanup.remove_all()
            self._uses.is_open = False
            self._cleanup.add_ending("its running work", self._finish_uses)
            await self._cleanup.end_all(failure)

    async def _open(self) -> None:
        """Runs the plugin's own code first, and then adds its parts."""
        plugin, scope = self.plugin, self._scope
        owner = type(plugin).__name__
        await interactions.perform(plugin.on_load(scope))
        for function in plugin.collected_parts.openers:
            await interactions.perform(function(scope))
        # From here on nothing waits, so nobody can see half a plugin.
        for event_type, function in plugin.provide_handlers():
            scope.subscribe(event_type, function)
        components = plugin.provide_components()
        hooks_lib.check_list(owner, "provide_components()", components)
        for component in components:
            scope.add_component(component)
        commands = plugin.provide_commands()
        hooks_lib.check_list(owner, "provide_commands()", commands)
        for command in commands:
            scope.add(command)
        plugin.collected_parts.start(scope)
        for timer in tasks.find_timers(plugin, make=timers.make_timer):
            scope.add_timer(timer)

    async def _finish_uses(self, _: BaseException | None) -> None:
        """Lets running commands and handlers end."""
        try:
            await self._uses.finish(self._patience)
        except asyncio.CancelledError:
            # Somebody is in a hurry. But what runs must still end
            # before its database closes. So each cancel ends one step.
            try:
                await self._uses.stop(self._patience)
            except asyncio.CancelledError:
                await self._uses.cut_off(self._patience)
