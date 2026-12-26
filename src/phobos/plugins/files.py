"""Reads the file of a plugin, also right after an edit."""

import contextlib
import importlib
from importlib import machinery
import importlib.util
import pathlib
import pkgutil
import sys
import traceback
import types
from typing import Self

from phobos import errors


class Imports:
    """The modules that one attempt to load brings.

    If the attempt fails, Python forgets them again, with every helper
    that the files import from their own program. Otherwise a fix in one
    of them would do nothing.
    """

    def __init__(self) -> None:
        """Starts before the first file."""
        self._new: list[str] = []
        self._old: dict[str, types.ModuleType] = {}

    def __enter__(self) -> Self:
        """Returns itself."""
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: types.TracebackType | None,
    ) -> None:
        """Puts everything back after an error."""
        if error is None:
            return
        for name in self._new:
            forget(name)
        sys.modules.update(self._old)
        for name, module in self._old.items():
            package, child = _find_place(name)
            if package is not None:
                setattr(package, child, module)

    def read(self, name: str) -> types.ModuleType:
        """Imports a file by its dotted name, such as `my_bot.dice`.

        Raises:
            errors.PluginError: There is no such file.
            Exception: What the code in the file raises.
        """
        if name == "__main__":
            raise errors.PluginError(
                "This is the program itself, and Python cannot read it "
                "again. Load the plugin as an object, with load(plugin)."
            )
        unknown = errors.PluginError(
            "There is no such file. Write its name as in an import, such as "
            "my_bot.plugins.dice."
        )
        if not all(name.split(".")):
            raise unknown  # Python has other errors for `.dice` and ``.
        importlib.invalidate_caches()  # The file can be brand-new.
        program = name.partition(".")[0]
        before = set(_find_loaded(program))
        try:
            return importlib.import_module(name)
        except BaseException as error:
            _delete_failed_copies(error, program)
            # What is missing can also be something that a file imports.
            if isinstance(error, ModuleNotFoundError) and _is_inside(
                name, error.name
            ):
                raise unknown from error
            raise
        finally:
            self._new += set(_find_loaded(program)) - before

    def forget(self, name: str) -> None:
        """Makes room for the new version of one file."""
        self._old = forget(name)


def list_names(package: types.ModuleType) -> list[str]:
    """Returns the names of all plugin files in a package.

    A package inside it counts as one file. Names that start with an
    underscore are left out.

    Args:
        package: The package, after Python has read it.

    Raises:
        errors.PluginError: There is no plugin file in it, or Python
            would not find some of them.
    """
    places: list[str] = list(getattr(package, "__path__", ()))
    names = [
        each.name
        for each in pkgutil.iter_modules(places)
        if not each.name.startswith("_")
    ]
    for place in places:
        for file in sorted(pathlib.Path(place).glob("*/*.py")):
            folder = file.parent.name
            if folder not in names and not folder.startswith(("_", ".")):
                raise errors.PluginError(
                    f"The folder {folder} has no __init__.py, so nothing in "
                    "it would load. Add an empty one, or start its name with "
                    "an underscore."
                )
    if not names:
        raise errors.PluginError("There is no file with a plugin in it.")
    return [f"{package.__name__}.{name}" for name in names]


def forget(name: str) -> dict[str, types.ModuleType]:
    """Makes Python read a file, and everything below it, again.

    Other modules that imported it keep the old one.

    Returns:
        What Python knew, by name.
    """
    known = {each: sys.modules.pop(each) for each in _find_loaded(name)}
    for module in known.values():
        _delete_copy(module.__spec__)
    package, child = _find_place(name)
    if package is not None and hasattr(package, child):
        # `from my_bot.plugins import dice` would still find it here.
        delattr(package, child)
    return known


def _find_loaded(name: str) -> list[str]:
    """Returns the names of a module and of all that is below it."""
    return [loaded for loaded in sys.modules if _is_inside(loaded, name)]


def _is_inside(name: str, package: str | None) -> bool:
    """Whether a module is this package, or is below it."""
    return f"{name}.".startswith(f"{package}.")


def _find_place(name: str) -> tuple[types.ModuleType | None, str]:
    """Returns the package around a module, and its name in there."""
    package, _, child = name.rpartition(".")
    return sys.modules.get(package), child


def _delete_copy(spec: machinery.ModuleSpec | None) -> None:
    """Deletes the compiled copy of a file.

    Python compares only whole seconds and the size of the file with it.
    After a quick edit, it could run the old code again.
    """
    # `spec.cached` would be wrong. In a program without sources, it is
    # the file itself.
    if spec is None or not spec.has_location or spec.origin is None:
        return
    copy = pathlib.Path(importlib.util.cache_from_source(spec.origin))
    # Where this is forbidden, Python could not write a copy either.
    with contextlib.suppress(OSError):
        copy.unlink(missing_ok=True)


def _delete_failed_copies(error: BaseException, program: str) -> None:
    """Deletes the copies of files that have raised an error.

    Python forgets such a module by itself, but it keeps the copy.
    """
    for frame, _ in traceback.walk_tb(error.__traceback__):
        spec: machinery.ModuleSpec | None = frame.f_globals.get("__spec__")
        if spec is not None and _is_inside(spec.name, program):
            _delete_copy(spec)
