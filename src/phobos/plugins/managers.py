"""Loads, unloads and reloads plugins."""

import asyncio
from collections.abc import (
    AsyncGenerator,
    Callable,
    Iterable,
    Mapping,
    Sequence,
)
import contextlib
import logging
from typing import Any, Self

from phobos import commands as commands_lib
from phobos import components as components_lib
from phobos import errors
from phobos import listeners
from phobos.plugins import base
from phobos.plugins import scopes
from phobos.plugins.loading import building
from phobos.plugins.loading import files
from phobos.plugins.loading import loading
from phobos.plugins.loading import mistakes
from phobos.plugins.loading import needs
from phobos.plugins.running import timing as timing_lib
from phobos.plugins.running import turns as turns_lib

_log = logging.getLogger(__name__)


class PluginManager:
    """Knows every plugin of a bot.

    A plugin loads completely or not at all. This works before the bot
    connects and later. What loads later has missed the earlier events,
    such as `GuildCreate`. New slash commands need `rest.set_commands`
    after that. A `Bot` does it itself.

    One thing happens at a time. Two calls at the same moment wait for
    each other.

    The end of the `async with` block unloads everything. After it,
    nothing can load any more.

    Example:
        manager = plugins.PluginManager(app, commands=registry)
        async with manager:
            await manager.load_folder("my_bot.plugins")
            ...
    """

    def __init__(
        self,
        app: object = None,
        *,
        dispatcher: listeners.Dispatcher | None = None,
        commands: commands_lib.CommandRegistry | None = None,
        components: components_lib.ComponentRegistry | None = None,
        patience: float = 5,
        on_change: Callable[[], None] | None = None,
        hold_timers: bool = False,
    ) -> None:
        """Starts without plugins.

        Without one of the registries, plugins that need it do not load.

        Args:
            app: What `create(app)` in the file of a plugin gets. It can
                be any object, for example with your database on it.
            dispatcher: Where handlers of events go.
            commands: Where commands go.
            components: Where buttons, menus and forms go.
            patience: The seconds that a running command or handler gets
                to finish when its plugin unloads. Then it is stopped,
                and gets the same time again to clean up, together with
                its error function and the answer to the person.
            on_change: Runs each time that plugins were loaded, reloaded
                or unloaded, also after a mistake. It must not wait or
                raise.
            hold_timers: Whether the timers of the plugins wait until
                somebody calls `start_timers`. A `Bot` does that when it
                has found no mistake. Without this, each timer starts
                with its plugin.
        """
        self._patience = patience
        self._turns = turns_lib.Turns(on_end=on_change)
        places = (dispatcher, commands, components)
        values = [place.shared for place in places if place is not None]
        self._timing = timing_lib.Timing(
            values[0] if values else None, is_open=not hold_timers
        )
        registries = scopes.Registries(
            dispatcher=dispatcher,
            commands=commands,
            components=components,
            timing=self._timing,
        )
        self._builder = building.Builder(
            app, registries, patience=patience, turns=self._turns
        )
        self._is_open = True
        self._loaded: dict[str, loading.LoadedPlugin] = {}
        self._moving: loading.LoadedPlugin | None = None
        """The plugin that loads or unloads now."""

    @property
    def loaded(self) -> Mapping[str, base.Plugin]:
        """Every loaded plugin by its name, the oldest first."""
        return {name: each.plugin for name, each in self._loaded.items()}

    def owns_task(self, task: asyncio.Task[Any]) -> bool:
        """Whether a plugin lives in this task.

        `on_load` runs in it, and it closes everything at the end. Never
        cancel it from outside, because that looks like an error to the
        plugin: a transaction undoes its work. Unload the plugin.
        """
        plugins = (*self._loaded.values(), self._moving)
        return any(
            each is not None and each.lives_in(task) for each in plugins
        )

    async def __aenter__(self) -> Self:
        """Returns the manager itself.

        Raises:
            errors.PluginError: A plugin was loaded in an event loop
                that has ended, so nothing of it is left.
        """
        for name, plugin in self._loaded.items():
            if plugin.has_ended:
                raise errors.PluginError(
                    f"The plugin {name!r} has ended together with the event "
                    "loop in which it was loaded. Load it in the loop in "
                    "which the bot runs."
                )
        self._is_open = True
        return self

    async def __aexit__(self, *_: object) -> None:
        """Unloads everything, and lets nothing load any more."""
        self._is_open = False
        await self.unload_all()

    async def load(self, plugin: base.Plugin) -> None:
        """Loads a plugin that is already an object.

        Args:
            plugin: An object, not a class.

        Raises:
            errors.PluginError: It cannot load. Nothing of it is left.
        """
        async with self._turn():
            await self._load_all([self._builder.prepare(plugin)])

    async def load_file(self, name: str) -> base.Plugin:
        """Loads the plugin in a file.

        The file has a function `create(app)` that returns the plugin,
        or a variable with the name `plugin`.

        If this fails, you can edit the file and its helpers, and try
        again. Only what the program had imported before stays as it is.

        Args:
            name: The dotted name, such as `my_bot.plugins.dice`.

        Returns:
            The plugin.

        Raises:
            errors.PluginError: It cannot load. Nothing of it is left.
        """
        async with self._turn():
            if self._has_file(name):
                raise errors.PluginError(
                    f"{name} is loaded already. Use reload after an edit."
                )
            with files.Imports() as imports:
                found = self._builder.read(name, imports)
                await self._load_all([found])
        return found.plugin

    async def load_folder(self, name: str) -> list[base.Plugin]:
        """Loads every file in a folder, or none after a mistake.

        One broken file stops all of them, and the error names every
        broken file. So a mistake shows up before the bot connects.

        Files that are loaded already stay as they are. Files that start
        with an underscore are left out. The order follows `needs`.

        Args:
            name: The dotted name, such as `my_bot.plugins`.

        Returns:
            The new plugins, in the order in which they were loaded.

        Raises:
            errors.PluginError: One of them cannot load. Nothing of this
                folder is left, except what was loaded before.
        """
        async with self._turn():
            known = {each.file for each in self._loaded.values() if each.file}
            with files.Imports() as imports:
                found = self._builder.read_folder(name, imports, known=known)
                return await self._load_all(found)

    async def reload(self, name: str) -> base.Plugin:
        """Reads the file of a plugin again, and runs the new code.

        If the new version does not load, the old one runs on, or it
        loads again with everything that it knew.

        First, this waits up to `patience` seconds for a moment in which
        no command or handler of the plugin runs. If there is none,
        nobody new comes in, and the last ones get the same time again
        before they are stopped. While the old version closes and the
        new one loads, neither one hears events or answers commands.

        This reads the file of the plugin again. If the plugin is a
        package, this reads every file in it. It does not read other
        files that the plugin imports, so restart the bot after you have
        changed one. In production, always restart.

        A command of the plugin may call this, but not in a new task,
        because the manager would wait for the command. A timer or a job
        of the plugin may not, because it ends with the old version.

        Args:
            name: The name of the plugin, not of its file.

        Returns:
            The new version.

        Raises:
            errors.PluginError: The new version cannot load. The text
                says why, and whether the old one runs.
        """
        async with self._turn():
            old = self._find(name)
            self._check_unused(old, "reloaded")
            file = old.file
            if file is None:
                raise errors.PluginError(
                    f"{name!r} was loaded as an object, so there is no file "
                    "to read again. Load it with load_file."
                )
            try:
                with files.Imports() as imports:
                    imports.forget(file)
                    new = self._builder.read(file, imports)
                    self._check_place(new, instead_of=old)
                    await old.hand_over(new.plugin)
                    await self._exchange(old, new)
            except errors.PluginError as error:
                outcome = "The old version still runs."
                if not self._has_file(file):
                    outcome = (
                        "The old version could not come back either, so the "
                        "plugin is not loaded. The log says why."
                    )
                raise errors.PluginError(f"{error} {outcome}") from error
            finally:
                if not self._has_file(file):
                    files.forget(file)
            _log.info("Reloaded %s", _join([new.name]))
        return new.plugin

    async def unload(self, name: str) -> None:
        """Unloads a plugin, with everything that it has started.

        Commands, clicks and handlers that run at that moment may go on
        for `patience` seconds, and then they are stopped. After that,
        error functions get the same time. Timers and jobs are
        cancelled. Errors while it closes go to the log.

        Args:
            name: The name of the plugin, not of its file.

        Raises:
            errors.PluginError: It is not loaded, or another plugin
                needs it.
        """
        async with self._turn():
            found = self._find(name)
            self._check_unused(found, "unloaded")
            await self._unload_all([found])

    async def unload_all(self) -> None:
        """Unloads every plugin, the newest first.

        A plugin that still loads is stopped at once. One that unloads
        already gets `patience` seconds for that.

        When the program ends, use `async with` instead. It does this,
        and also refuses what wants to load later.
        """
        self._check_caller()
        # Nobody needs what still loads, but a database that closes may
        # have something to write.
        is_loading = self._moving is not None and self._moving.is_loading
        seconds = 0 if is_loading else self._patience
        async with self._turns.take_last(seconds=seconds):
            await self._unload_all([*self._loaded.values()][::-1])

    def start_timers(self) -> None:
        """Starts the timers that wait because of `hold_timers`.

        What loads later starts its timers at once. A second call
        changes nothing.
        """
        self._timing.open()

    def list_missing(self) -> list[str]:
        """Returns one sentence for each value that a timer lacks.

        Commands, buttons and handlers are not in it, because each
        registry knows its own.
        """
        return self._timing.list_missing()

    @contextlib.asynccontextmanager
    async def _turn(self) -> AsyncGenerator[None]:
        """Waits until nobody else loads or unloads a plugin."""
        self._check_caller()
        if not self._is_open:
            raise errors.PluginError(
                "The program ends, so no plugin can load or unload any more."
            )
        async with self._turns.take():
            yield

    def _check_caller(self) -> None:
        """Refuses a call from a plugin that loads or unloads now."""
        moving = self._moving
        if moving is not None and turns_lib.has_mark(moving.mark):
            raise errors.PluginError(
                f"The plugin {moving.name!r} loads or unloads right now, and "
                "it would wait for itself. Write the plugins that it uses "
                "into its needs, and load them before."
            )

    async def _load_all(
        self, plugins: Sequence[loading.LoadedPlugin]
    ) -> list[base.Plugin]:
        """Loads some plugins or none, and says so."""
        found = await self._start_all(plugins)
        if found:
            _log.info("Loaded %s", _join([each.name for each in found]))
        return found

    async def _unload_all(
        self, plugins: Sequence[loading.LoadedPlugin]
    ) -> None:
        """Unloads some plugins, and says so."""
        await self._stop_all(plugins)
        if plugins:
            _log.info("Unloaded %s", _join([each.name for each in plugins]))

    async def _start_all(
        self, plugins: Sequence[loading.LoadedPlugin]
    ) -> list[base.Plugin]:
        """Loads some plugins in the right order, or none of them."""
        by_name: dict[str, loading.LoadedPlugin] = {}
        for plugin in plugins:
            _check_name(plugin, {**self._loaded, **by_name})
            by_name[plugin.name] = plugin
        order = needs.sort([each.plugin for each in plugins], self._loaded)
        started: list[loading.LoadedPlugin] = []
        try:
            for name in order:
                await self._start(by_name[name])
                started.append(by_name[name])
        except BaseException:
            await self._stop_all(reversed(started))
            raise
        return [each.plugin for each in started]

    async def _stop_all(self, plugins: Iterable[loading.LoadedPlugin]) -> None:
        """Unloads some plugins. A cancel waits until all are done."""
        cancel: asyncio.CancelledError | None = None
        for plugin in plugins:
            try:
                await self._stop(plugin)
            except asyncio.CancelledError as error:
                cancel = error
            if plugin.file is not None:
                files.forget(plugin.file)
        if cancel is not None:
            raise cancel

    async def _exchange(
        self, old: loading.LoadedPlugin, new: loading.LoadedPlugin
    ) -> None:
        """Changes to the new version, or back to the old one."""
        try:
            await self._stop(old)
            await self._start(new)
        except errors.PluginError:
            await self._bring_back(old, seconds=None)
            raise
        except asyncio.CancelledError:
            # The cancel is used up, so from here on, only a time limit
            # can stop an old version that hangs too.
            await self._bring_back(old, seconds=self._patience)
            raise

    async def _bring_back(
        self, old: loading.LoadedPlugin, *, seconds: float | None
    ) -> None:
        """Loads the old version again. The log says how that went."""
        try:
            async with asyncio.timeout(seconds):
                await self._start(self._builder.prepare(old.plugin, old.file))
        except BaseException as error:
            _log.exception(
                "The old version of %r did not come back, so the plugin is "
                "not loaded",
                old.name,
            )
            if not isinstance(error, errors.PluginError | TimeoutError):
                raise
        else:
            _log.warning(
                "The reload of %r did not work, so the old version runs again",
                old.name,
            )

    async def _start(self, plugin: loading.LoadedPlugin) -> None:
        """Loads one plugin, and remembers it."""
        self._moving = plugin
        _log.debug("The plugin %r loads", plugin.name)
        before = f"The plugin {plugin.name!r} was not loaded. "
        try:
            with mistakes.explained(before):
                await plugin.start()
        finally:
            self._moving = None
        self._loaded[plugin.name] = plugin

    async def _stop(self, plugin: loading.LoadedPlugin) -> None:
        """Unloads one plugin, and forgets it."""
        self._moving = plugin
        _log.debug("The plugin %r unloads", plugin.name)
        del self._loaded[plugin.name]
        try:
            await plugin.stop()
        finally:
            self._moving = None

    def _find(self, name: str) -> loading.LoadedPlugin:
        """Returns a loaded plugin."""
        if name not in self._loaded:
            raise errors.PluginError(
                f"No plugin with the name {name!r} is loaded."
                f"{errors.did_you_mean(name, self._loaded)}"
            )
        return self._loaded[name]

    def _has_file(self, file: str) -> bool:
        """Whether the plugin of this file is loaded."""
        return any(each.file == file for each in self._loaded.values())

    def _check_unused(self, plugin: loading.LoadedPlugin, what: str) -> None:
        """Refuses to take away what other plugins need."""
        users = [
            repr(name)
            for name, other in self._loaded.items()
            if plugin.name in other.needs
        ]
        if users:
            one = len(users) == 1
            raise errors.PluginError(
                f"{plugin.name!r} cannot be {what}, because "
                f"{' and '.join(users)} {'needs' if one else 'need'} it. "
                f"Unload {users[0] if one else 'them'} first."
            )

    def _check_place(
        self,
        plugin: loading.LoadedPlugin,
        *,
        instead_of: loading.LoadedPlugin,
    ) -> None:
        """Refuses a new version whose name or needs do not fit."""
        others = {
            name: each
            for name, each in self._loaded.items()
            if each is not instead_of
        }
        _check_name(plugin, others)
        needs.sort([plugin.plugin], others)


def _join(names: Sequence[str]) -> str:
    """Names one plugin or several in a sentence."""
    start = "the plugin" if len(names) == 1 else "the plugins"
    return f"{start} {', '.join(names)}"


def _check_name(
    plugin: loading.LoadedPlugin, others: Mapping[str, loading.LoadedPlugin]
) -> None:
    """Refuses two plugins with one name."""
    other = others.get(plugin.name)
    if other is not None and other.plugin is plugin.plugin:
        raise errors.PluginError(f"{plugin.name!r} is loaded already.")
    if other is not None:
        places = " and ".join(
            each.file or type(each.plugin).__name__ for each in (other, plugin)
        )
        raise errors.PluginError(
            f"Two plugins have the name {plugin.name!r}: {places}. Rename "
            "one of them."
        )
