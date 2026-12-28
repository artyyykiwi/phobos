"""A plugin, as a class or as an object with decorators."""

from collections.abc import Callable, Sequence
import functools
import inspect
import logging
from typing import Any, Final, override

from phobos import callables
from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import hooks as hooks_lib
from phobos import listeners
from phobos import permissions
from phobos import tasks
from phobos.plugins import holders
from phobos.plugins import scopes
from phobos.plugins.loading import collecting
from phobos.plugins.loading import mistakes

_log = logging.getLogger(__name__)

_PLAIN: Final = (
    "save",
    "restore",
    "provide_commands",
    "provide_components",
    "provide_handlers",
)
"""Methods that Phobos calls without waiting for them."""

_GUARDS: Final = (
    "checks",
    "hooks",
    "needs",
    "on_load",
    "is_enabled",
    *_PLAIN,
)
"""With a typing mistake, each of these would do nothing."""

_ENDS: Final = ("cog_unload", "on_close", "on_stop", "on_unload")
"""How people call a method for the end of a plugin. There is none."""


class Plugin(listeners.Listener, holders.FeatureHolder):
    """One feature of a bot: its events, commands, buttons and timers.

    Extend it, and mark methods with `@listeners.listen` and
    `@tasks.every`. Or use it as it is, and write functions below its
    decorators:

        plugin = plugins.Plugin("dice")

        @plugin.command()
        async def roll(context: interactions.Context) -> None: ...

    Nothing runs until a `PluginManager` loads it.
    """

    name: str
    """What `reload`, `unload` and the `needs` of others call it."""

    needs: Sequence[str] = ()
    """The names of plugins that must be loaded before this one."""

    checks: Sequence[hooks_lib.Check] = ()
    """They run before the checks of each command and each button."""

    hooks: Sequence[hooks_lib.Hook] = ()
    """They run around the hooks of each command and each button."""

    _server_rule: Callable[[int], bool] | None = None

    def __init__(
        self,
        name: str | None = None,
        *,
        needs: Sequence[str] | None = None,
        checks: Sequence[hooks_lib.Check] | None = None,
        hooks: Sequence[hooks_lib.Hook] | None = None,
        is_enabled: Callable[[int], bool] | None = None,
    ) -> None:
        """Sets what the class does not say.

        A subclass can have all of this as attributes. Then it does not
        have to call this method.

        Args:
            name: What others call the plugin.
            needs: The names of plugins that must be loaded before.
            checks: They run before the checks of each command.
            hooks: They run around the hooks of each command.
            is_enabled: See the method with this name.
        """
        # What is left out must not hide an attribute of the class.
        if name is not None:
            self.name = name
        if needs is not None:
            self.needs = needs
        if checks is not None:
            self.checks = checks
        if hooks is not None:
            self.hooks = hooks
        if is_enabled is not None:
            self._server_rule = is_enabled

    @functools.cached_property
    def collected_parts(self) -> collecting.Collection:
        """What the decorators have collected. The manager reads it."""
        return collecting.Collection()

    async def on_load(self, scope: scopes.Scope) -> None:
        """Opens what the plugin needs. Override it for that.

        It runs before anything is registered. If it raises, the plugin
        does not load, and everything in the scope is closed.

        It cannot load other plugins. Write them into `needs`.

        Args:
            scope: Closes everything again when the plugin unloads.
        """

    def provide_commands(self) -> Sequence[commands.AnyCommand]:
        """Returns the commands of the plugin. Override it for that."""
        return ()

    def provide_components(self) -> Sequence[components.Component]:
        """Returns its buttons, menus, pages and forms."""
        return ()

    def is_enabled(self, guild_id: int) -> bool:
        """Whether it works in a server. Override it to turn it off.

        Events, commands, suggestions, buttons and forms then stop in
        that server. Direct messages always work, and timers go on.

        Phobos asks for every single event, so this must be fast: look
        into a `set`, not into a database. If it raises, the plugin is
        off for that moment, and the log gets the error.

        Args:
            guild_id: The ID of the server.
        """
        return self._server_rule is None or self._server_rule(guild_id)

    def save(self) -> Any:  # noqa: ANN401 - only the plugin knows it.
        """Returns what the next version needs after a reload.

        Use plain data: numbers, text, lists and dicts of them. After a
        reload, the classes in the file of the plugin are new. An object
        of the old class still has its old code, and `isinstance` says
        no to it. Classes from other files are fine.

        Return copies, such as `list(self.queue)`. If the new version
        does not load, the old one goes on with what it has.

        Commands and handlers have ended when Phobos calls this, and so
        have their error functions and suggestions. Jobs and timers have
        not, so what they change later is lost.

        Without an override, or with `None`, the new version starts from
        zero.
        """
        return None

    def restore(self, state: Any) -> None:  # noqa: ANN401
        """Takes what `save` of the old version has returned.

        It runs before `on_load`, and before anything of the old version
        closes. If it raises, the old version goes on.
        """

    def when_loaded[F: collecting.LoadFunction](self, function: F) -> F:
        """Marks a function that does the work of `on_load`.

        Args:
            function: An `async def` that gets the `Scope`.

        Raises:
            errors.PluginError: It is no `async def`.
        """
        self.collected_parts.add_opener(function)
        return function

    @override
    def subscribe[E: events.Event](
        self, event_type: type[E], function: listeners.HandlerFunction[E]
    ) -> Callable[[], None]:
        listeners.Handler(event_type, function)  # Mistakes show up here.
        return self.collected_parts.add(
            lambda scope: scope.subscribe(event_type, function)
        )

    @override
    def add(self, command: commands.AnyCommand) -> Callable[[], None]:
        return self.collected_parts.add(lambda scope: scope.add(command))

    @override
    def add_component(
        self, component: components.Component
    ) -> Callable[[], None]:
        return self.collected_parts.add(
            lambda scope: scope.add_component(component)
        )

    @override
    def add_timer(self, timer: tasks.Timer) -> Callable[[], None]:
        return self.collected_parts.add(lambda scope: scope.add_timer(timer))

    def validate(self) -> None:
        """Looks for mistakes. Phobos calls this before it loads it.

        Raises:
            errors.PhobosError: Something is missing or wrong.
        """
        cls = type(self)
        owner = cls.__name__
        name: object = getattr(self, "name", None)
        if not isinstance(name, str) or not name:
            raise errors.PluginError(
                f"{owner}: it has no name. Write one into the class, such as "
                'name = "reports", or use plugins.Plugin("reports").'
            )
        if cls is Plugin:
            owner = f"Plugin({name!r})"
        _refuse_other_names(owner, self)
        hooks_lib.check_spelling(owner, self, guards=_GUARDS)
        _refuse_permission(owner, self.needs)
        hooks_lib.check_list(owner, "needs", self.needs)
        _check_needs(owner, self.needs)
        hooks_lib.check_surroundings(owner, self.checks, self.hooks)
        hooks_lib.check_methods(owner, self, ("on_load",))
        self._check_plain_methods(owner)
        if (cls.save is Plugin.save) != (cls.restore is Plugin.restore):
            raise errors.PluginError(
                f"{owner}: it has only one of save and restore. Write both, "
                "or a reload would lose the state."
            )
        for setting in ("ephemeral", "guild_only", "nsfw"):
            if hasattr(self, setting):
                raise errors.PluginError(
                    f"{owner}: a plugin has no {setting}, so it would change "
                    "nothing. Write it into each command."
                )
        self._check_event_names(owner)

    def _check_plain_methods(self, owner: str) -> None:
        """Refuses `is_enabled = True` and `async def is_enabled`.

        Raises:
            errors.PluginError: Phobos could not call a method.
        """
        rule = self._server_rule
        if rule is not None and type(self).is_enabled is not Plugin.is_enabled:
            raise errors.PluginError(
                f"{owner}: it has two is_enabled, a method and an argument. "
                "Remove one of them."
            )
        problems = {
            name: callables.find_method_problem(self, name) for name in _PLAIN
        }
        problems["is_enabled"] = callables.find_plain_problem(
            self.is_enabled if rule is None else rule, "guild_id"
        )
        for name, problem in problems.items():
            if problem:
                raise errors.PluginError(f"{owner}.{name}: {problem}")

    def _check_event_names(self, owner: str) -> None:
        """Refuses `on_message_create` without a mark.

        Raises:
            errors.PluginError: Nobody would ever call a method.
        """
        if isinstance(self, listeners.NamedListener):
            raise errors.PluginError(
                f"{owner}: a plugin cannot be a NamedListener itself. Add "
                "one with self.add_listener(...) in __init__."
            )
        with mistakes.explained(f"{owner}.provide_handlers: "):
            heard = [function for _, function in self.provide_handlers()]
        known = {**events.KINDS, **events.WEBHOOK_KINDS}
        for name, kind in known.items():
            method = getattr(self, f"on_{name.lower()}", None)
            if inspect.ismethod(method) and method not in heard:
                raise errors.PluginError(
                    f"{owner}.on_{name.lower()}: nobody calls it. Write "
                    f"@listeners.listen(events.{kind.__name__}) above it. If "
                    "other code calls it, give it another name."
                )
        for name in mistakes.find_unused(self):
            if name.startswith("on_") and getattr(self, name) not in heard:
                _look_at_name(owner, name)


def _refuse_other_names(owner: str, plugin: Plugin) -> None:
    """Explains how a plugin opens and closes something.

    Raises:
        errors.PluginError: It has a method that only other libraries
            call, or a method for the end.
    """
    unused = mistakes.find_unused(plugin)
    if "cog_load" in unused:
        raise errors.PluginError(
            f"{owner}.cog_load: nobody calls it. Write "
            "async def on_load(self, scope) instead."
        )
    for name in _ENDS:
        if name in unused:
            raise errors.PluginError(
                f"{owner}.{name}: nobody calls it. Open what must close again "
                "in on_load, with await scope.enter(...). Then Phobos closes "
                "it when the plugin unloads."
            )


def _look_at_name(owner: str, name: str) -> None:
    """Explains a method `on_...` that nothing in its class calls.

    Raises:
        errors.PluginError: It has the name of an event, so somebody
            waits for that event.
    """
    kind = listeners.guess_event(name)
    if kind is not None:
        raise errors.PluginError(
            f"{owner}.{name}: nobody calls it. Write "
            f"@listeners.listen(events.{kind.__name__}) above it. If other "
            "code calls it, give it another name."
        )
    # A button in the same file may call `on_paid`. Nobody can know.
    _log.warning(
        "%s.%s: nothing in this class calls it. If it is for an event, write "
        "@listeners.listen() above it, and give its parameter the type of "
        "the event, such as events.MessageCreate.",
        owner,
        name,
    )


def _refuse_permission(owner: str, needs: object) -> None:
    """Explains `needs` to somebody who knows it from a command."""
    if isinstance(needs, permissions.Permissions):
        raise errors.PluginError(
            f"{owner}: needs of a plugin takes the names of other plugins. "
            "For a permission, write checks=[hooks.Needs(...)], or needs= in "
            "each command."
        )


def _check_needs(owner: str, needs: Sequence[object]) -> None:
    """Refuses plugins in the place of their names."""
    for needed in needs:
        if not isinstance(needed, str):
            raise errors.PluginError(
                f"{owner}: needs takes the names of plugins, but there is "
                f"{needed!r} in it."
            )
