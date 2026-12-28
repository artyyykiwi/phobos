"""Makes plugins that can load, but starts nothing."""

from collections.abc import Collection
import inspect
import logging
import types

from phobos import errors
from phobos.plugins import base
from phobos.plugins import scopes
from phobos.plugins.loading import files
from phobos.plugins.loading import loading
from phobos.plugins.loading import mistakes
from phobos.plugins.running import turns as turns_lib

_log = logging.getLogger(__name__)


class Builder:
    """Finds the plugins in files, and looks for mistakes in them."""

    def __init__(
        self,
        app: object,
        registries: scopes.Registries,
        *,
        patience: float,
        turns: turns_lib.Turns,
    ) -> None:
        """Keeps what each plugin needs.

        Args:
            app: What `create(app)` in a file gets.
            registries: Where the parts of a plugin go.
            patience: The seconds that running work gets at the end.
            turns: Who calls the manager.
        """
        self._app = app
        self._registries = registries
        self._patience = patience
        self._turns = turns

    def prepare(
        self, plugin: base.Plugin, file: str | None = None
    ) -> loading.LoadedPlugin:
        """Looks for mistakes in a plugin.

        Args:
            plugin: The plugin.
            file: The dotted name of its file, if it has one.

        Raises:
            errors.PluginError: It has one.
        """
        if not _is_plugin(plugin):
            advice = "Load an object, such as Reports()."
            if isinstance(plugin, str):
                advice += " For a file, write load_file(...)."
            raise errors.PluginError(f"{plugin!r} is no plugin. {advice}")
        # Without a file, the plugin names itself.
        with mistakes.explained("" if file is None else f"{file}: "):
            plugin.validate()
        return loading.LoadedPlugin(
            plugin,
            self._registries,
            file=file,
            patience=self._patience,
            turns=self._turns,
        )

    def read(self, file: str, imports: files.Imports) -> loading.LoadedPlugin:
        """Builds the plugin of a file.

        Args:
            file: The dotted name.
            imports: What reads it.

        Raises:
            errors.PluginError: Something is wrong with the file.
        """
        _log.debug("Reading the plugin in %s", file)
        with mistakes.explained(f"{file}: "):
            plugin = _build(imports.read(file), self._app)
        return self.prepare(plugin, file)

    def read_folder(
        self, folder: str, imports: files.Imports, *, known: Collection[str]
    ) -> list[loading.LoadedPlugin]:
        """Builds the plugins of all files, or lists every problem.

        Args:
            folder: The dotted name.
            imports: What reads the files.
            known: Files that are loaded already.

        Raises:
            errors.PluginError: Something is wrong with some of them.
        """
        with mistakes.explained(f"{folder}: "):
            names = files.list_names(imports.read(folder))
        found: list[loading.LoadedPlugin] = []
        problems: list[errors.PluginError] = []
        for name in names:
            if name in known:
                continue
            try:
                found.append(self.read(name, imports))
            except errors.PluginError as problem:
                problems.append(problem)
        if problems:
            raise errors.PluginError(
                f"Nothing in {folder} was loaded. "
                + " ".join(str(problem) for problem in problems)
            ) from ExceptionGroup("Broken files", problems)
        return found


def _build(module: types.ModuleType, app: object) -> base.Plugin:
    """Returns the plugin of a file.

    The file has a function `create(app)`, or a variable `plugin`.

    Args:
        module: The file, after Python has read it.
        app: What `create` gets.

    Raises:
        errors.PluginError: There is no plugin in it.
    """
    found: object = getattr(module, "plugin", None)
    create: object = getattr(module, "create", None)
    # Below a decorator, `create` can also be a command or a handler.
    if isinstance(found, base.Plugin) and (
        not callable(create) or inspect.iscoroutinefunction(create)
    ):
        return found
    if inspect.iscoroutinefunction(create):
        raise errors.PluginError(
            "Write create without async, because Phobos does not wait for "
            "it. Slow work belongs into on_load."
        )
    if not callable(create):
        raise errors.PluginError(
            "There is no plugin in this file. Write plugin = plugins.Plugin("
            '"name"), or a function create(app) that returns one. If the '
            "file is only a helper, start its name with an underscore."
        )
    made: object = create(app)
    if not isinstance(made, base.Plugin):
        raise errors.PluginError(
            f"create returned {type(made).__name__}, but it must return a "
            "plugin. Is a return missing?"
        )
    if isinstance(found, base.Plugin) and found is not made:
        raise errors.PluginError(
            "This file has two plugins, one in the variable plugin and one "
            "from create. Remove one of them."
        )
    return made


def _is_plugin(value: object) -> bool:
    """Whether this is a plugin. Type checkers can miss a mistake."""
    return isinstance(value, base.Plugin)
