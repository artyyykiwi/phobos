"""Keeps what a plugin adds before it is loaded."""

from collections.abc import Callable, Coroutine, Generator
import contextlib
import inspect
from typing import Any

from phobos import callables
from phobos import errors
from phobos.plugins import scopes
from phobos.plugins.running import cleaning

type LoadFunction = Callable[[scopes.Scope], Coroutine[Any, Any, object]]
"""An `async def` that opens what a plugin needs."""

type Recipe = Callable[[scopes.Scope], cleaning.Remover]
"""Adds one thing to a scope. It works for each new scope again."""


class Collection:
    """What the decorators of one plugin have collected."""

    def __init__(self) -> None:
        """Starts empty."""
        self._openers: list[LoadFunction] = []
        self._recipes: list[Recipe] = []
        self._removers: dict[Recipe, cleaning.Remover] = {}
        """How to remove each thing while the plugin is loaded."""

        self._is_in_use = False

    @property
    def openers(self) -> tuple[LoadFunction, ...]:
        """The functions that run first."""
        return tuple(self._openers)

    def add_opener(self, function: LoadFunction) -> None:
        """Keeps a function that runs while the plugin loads.

        Raises:
            errors.PluginError: It is no `async def`, it does not take
                the scope, or the plugin is loaded already.
        """
        self._check_free()
        name = getattr(function, "__name__", repr(function))
        if not inspect.iscoroutinefunction(function):
            raise errors.PluginError(
                f"{name}: write it with async def, so it can wait."
            )
        if problem := callables.find_problem(function, "scope"):
            raise errors.PluginError(f"{name}: {problem}")
        self._openers.append(function)

    def add(self, recipe: Recipe) -> cleaning.Remover:
        """Keeps one thing.

        Returns:
            A function that removes it, also from a loaded plugin.

        Raises:
            errors.PluginError: The plugin is loaded already.
        """
        self._check_free()
        self._recipes.append(recipe)

        def remove() -> None:
            if recipe in self._recipes:
                self._recipes.remove(recipe)
            if (remove_now := self._removers.pop(recipe, None)) is not None:
                remove_now()

        return remove

    @contextlib.contextmanager
    def in_use(self) -> Generator[None]:
        """Goes around the time in which the plugin is loaded.

        Raises:
            errors.PluginError: Another manager has loaded this object.
        """
        if self._is_in_use:
            raise errors.PluginError(
                "This object is loaded already. Make a new one."
            )
        self._is_in_use = True
        try:
            yield
        finally:
            self._is_in_use = False
            self._removers.clear()

    def start(self, scope: scopes.Scope) -> None:
        """Adds everything to a scope."""
        for recipe in self._recipes:
            self._removers[recipe] = recipe(scope)

    def _check_free(self) -> None:
        """Refuses what would be ignored, or added twice."""
        if self._is_in_use:
            raise errors.PluginError(
                "A loaded plugin takes nothing new. Use the scope that "
                "on_load gets, such as scope.add(...)."
            )
