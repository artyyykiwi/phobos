"""Explains what went wrong in the code of a plugin."""

from collections.abc import Generator, Iterator
import contextlib
import types

from phobos import callables
from phobos import errors
from phobos import tasks


@contextlib.contextmanager
def explained(before: str = "", *, after: str = "") -> Generator[None]:
    """Turns every error in the block into one that names the plugin.

    Args:
        before: What stands before the text of the error.
        after: What stands behind it.

    Raises:
        errors.PluginError: Something went wrong.
    """
    try:
        yield
    except (Exception, SystemExit) as error:  # Any code can be in there.
        text = str(error)
        if not isinstance(error, errors.PhobosError):
            # A text such as "'count'" means nothing without its name.
            text = f"{type(error).__name__}: {text}"
        if not text.endswith((".", "?", "!")):
            text += "."
        raise errors.PluginError(f"{before}{text}{after}") from error


def find_unused(plugin: object) -> list[str]:
    """Finds each `async def` in a class that nobody seems to call.

    Phobos calls some by their names, timers call those with a mark, and
    the class itself can call the others, also by a name as text, as in
    `getattr(self, f"on_{word}")`. Handlers are here too, because only
    the plugin knows them.
    """
    found: dict[str, list[types.FunctionType]] = {}
    for kind in type(plugin).__mro__:
        if not callables.is_from_phobos(kind):
            for name, value in vars(kind).items():
                if isinstance(value, types.FunctionType):
                    found.setdefault(name, []).append(value)
    called = {
        each
        for name, functions in found.items()
        for function in functions
        for each in _list_names(function.__code__)
        if each != name
    }
    beginnings = tuple(each for each in called if each.endswith("_"))
    ready = {
        name
        for kind in type(plugin).__mro__
        if callables.is_from_phobos(kind)
        for name in vars(kind)
    }
    return [
        name
        for name, functions in found.items()
        if name not in called | ready
        and not name.startswith(beginnings)
        and callables.is_async(functions[0])
        and not any(map(_is_timer, functions))
    ]


def _list_names(code: types.CodeType) -> Iterator[str]:
    """Yields every name that a function uses, also deep inside.

    A text can be a name too, or the beginning of one.
    """
    yield from code.co_names
    for inside in code.co_consts:
        if isinstance(inside, str):
            yield inside
        if isinstance(inside, types.CodeType):
            yield from _list_names(inside)


def _is_timer(function: types.FunctionType) -> bool:
    """Whether a method has the mark of a timer."""
    try:
        return bool(tasks.find_timers(function))
    except ValueError:  # It has one, and `self` is still missing.
        return True
