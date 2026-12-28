"""Looks at functions before anybody calls them.

Python notices a missing parameter only during the call. For a bot, that
is when somebody clicks. This finds it when the function is added.
"""

from collections.abc import Callable, Sequence
import contextlib
import functools
import inspect
import sys
import types
from typing import Any, Final

if sys.version_info >= (3, 14):
    import annotationlib

_PHOBOS: Final = __name__.partition(".")[0]

_REST: Final = (
    inspect.Parameter.VAR_POSITIONAL,
    inspect.Parameter.VAR_KEYWORD,
)
"""`*args` and `**settings` can stay empty."""

_FOR_WITH: Final = contextlib.contextmanager.__code__.co_consts
_FOR_ASYNC_WITH: Final = contextlib.asynccontextmanager.__code__.co_consts
"""What these decorators put around a function has its code in here."""


def find_problem(function: Callable[..., Any], *given: str) -> str:
    """Says why a call could not work. It runs nothing.

    A decorator may fill in values itself. So this looks at the outside
    of a function, and not at what is inside `functools.wraps`.

    Args:
        function: What Phobos calls later.
        *given: What Phobos passes in by position, such as `context`.

    Returns:
        What is wrong, what to do, and where the function is. Nothing if
        the call works, or if nobody can know that before.
    """
    if not callable(function):
        return f"it must be a function, but it is {describe(function)}."
    opened = _open(function)
    try:
        signature = read_signature(opened, follow_wrapped=False)
    except (TypeError, ValueError):
        # Python knows little about functions in C.
        problem = "it must take self." if inspect.ismethod(opened) else ""
    else:
        problem = _compare(signature, given)
    return problem and problem + _find_place(function)


def find_plain_problem(function: Callable[..., Any], *given: str) -> str:
    """Does the same for a function whose answer Phobos needs at once.

    With `async` or `yield`, a call returns an object and no answer. The
    object counts as true, so nobody else would notice.

    Args:
        function: What Phobos calls later.
        *given: What Phobos passes in by position.
    """
    if not _is_plain(function):
        return (
            "it has async or yield, but Phobos needs its answer at once. "
            f"Write it without them.{_find_place(function)}"
        )
    return find_problem(function, *given)


def find_waiting_problem(method: Callable[..., Any], *given: str) -> str:
    """Says why `await` with the answer of a method could not work.

    Args:
        method: What Phobos calls later.
        *given: What Phobos passes in by position.

    Returns:
        One whole sentence. Nothing if it works.
    """
    name = get_name(method)
    if not is_async(method):
        return f"{name} must be written with async def, so it can wait."
    problem = find_problem(method, *given)
    return problem and f"{name} cannot work, because {problem}"


def find_method_problem(owner: object, name: str) -> str:
    """Compares a method with the one in Phobos that it replaces.

    Args:
        owner: The object with the method.
        name: What the method is called.

    Returns:
        The same as `find_problem`. Nothing if it replaces none.
    """
    replaced = [
        vars(kind)[name]
        for kind in type(owner).__mro__
        if name in vars(kind) and is_from_phobos(kind)
    ]
    if not replaced:
        return ""
    method = getattr(owner, name)
    if is_async(method) and not is_async(replaced[-1]):
        return (
            "write it without async, because Phobos does not wait for it."
            f"{_find_place(method)}"
        )
    _, *given = read_signature(replaced[-1]).parameters
    return find_problem(method, *given)


def can_open(function: object) -> bool:
    """Whether `async with function(...)` could work.

    An ordinary function can return anything. So this says no only to
    what surely fails.
    """
    if not callable(function) or not _is_plain(function):
        return False
    inside = _find_function(function)
    if inside is None:
        return True
    if inside.__code__ in _FOR_ASYNC_WITH:
        made_of = getattr(inside, "__wrapped__", None)
        return not (
            is_async(made_of) or _is_a(inspect.isgeneratorfunction, made_of)
        )
    return inside.__code__ not in _FOR_WITH


def get_name(function: object) -> str:
    """Returns how programmers call a function, such as `Store.save`.

    An error and a log can show it. The `repr` of a `functools.partial`
    also has the values in it, and one can be the password of a
    database.
    """
    while isinstance(function, functools.partial):
        function = function.func
    if not callable(function):
        return describe(function)  # Somebody mixed something up.
    name: str = getattr(function, "__qualname__", type(function).__qualname__)
    # Python writes `test_it.<locals>.Reports.remind` here.
    return name.rpartition("<locals>.")[2]


def describe(value: object) -> str:
    """Names a value for an error, without the texts in it.

    Such an error can come while the bot runs, and then it goes to the
    log. The value can be a message, or a text that somebody entered.
    """
    if value is None or isinstance(value, int | float | type):
        return repr(value)
    return type(value).__name__


def is_async(function: object) -> bool:
    """Whether this is an `async def`, or an object that acts so."""
    return _is_a(inspect.iscoroutinefunction, function)


def is_from_phobos(function: object) -> bool:
    """Whether a method is the one that comes with Phobos."""
    module = getattr(function, "__module__", None) or ""
    return module.partition(".")[0] == _PHOBOS


def read_signature(
    function: Callable[..., Any], *, follow_wrapped: bool = True
) -> inspect.Signature:
    """Reads the parameters without a look at the annotations.

    Raises:
        TypeError: This cannot be called.
        ValueError: Python does not know the parameters.
    """
    if sys.version_info >= (3, 14):
        # A name in there may exist only for type checkers.
        return inspect.signature(
            function,
            follow_wrapped=follow_wrapped,
            annotation_format=annotationlib.Format.FORWARDREF,
        )
    return inspect.signature(function, follow_wrapped=follow_wrapped)


def _compare(signature: inspect.Signature, given: Sequence[str]) -> str:
    """Says why these parameters do not fit what Phobos passes in."""
    values = " and ".join(given)
    try:
        filled = signature.bind_partial(*given).arguments
    except TypeError:
        return (
            f"it takes too few values. Phobos passes in {values}, so add a "
            "parameter."
        )
    needed = " and ".join(
        repr(name)
        for name, parameter in signature.parameters.items()
        if parameter.default is inspect.Parameter.empty
        and parameter.kind not in _REST
        and name not in filled
    )
    if not needed:
        return ""
    if "self" in filled:
        return (
            "it is a method, and there is no object to call it on. Write it "
            "outside the class, or take it from an object."
        )
    return (
        f"it asks for {needed}, but Phobos passes in "
        f"{f'only {values}' if given else 'nothing'}. Remove that, or give "
        "it a default."
    )


def _open(function: Callable[..., Any]) -> Callable[..., Any]:
    """Returns the same call without the helper of `contextlib`.

    That one takes anything, and passes it on to the function inside.
    """
    if isinstance(function, functools.partial):
        return functools.partial(
            _open(function.func), *function.args, **function.keywords
        )
    if isinstance(function, types.MethodType):
        return types.MethodType(_open(function.__func__), function.__self__)
    if isinstance(function, types.FunctionType):
        is_helper = function.__code__ in _FOR_ASYNC_WITH
        wrapped: Callable[..., Any] = getattr(
            function, "__wrapped__", function
        )
        return wrapped if is_helper else function
    if isinstance(function, type) or _find_function(function) is None:
        return function
    thing: Any = function  # Type checkers see no `__call__` on it.
    return _open(thing.__call__)


def _is_plain(function: object) -> bool:
    """Whether a call does the work, and returns the answer."""
    return not any(
        _is_a(kind, function)
        for kind in (
            inspect.iscoroutinefunction,
            inspect.isgeneratorfunction,
            inspect.isasyncgenfunction,
        )
    )


def _is_a(kind: Callable[[object], bool], function: object) -> bool:
    """Asks for the function, and for the one inside an object."""
    return kind(function) or kind(_find_function(function))


def _find_function(value: object) -> types.FunctionType | None:
    """Finds the function in methods, partials and objects."""
    while isinstance(value, functools.partial | types.MethodType):
        value = (
            value.func
            if isinstance(value, functools.partial)
            else value.__func__
        )
    if not isinstance(value, types.FunctionType):
        value = type(value).__call__
    return value if isinstance(value, types.FunctionType) else None


def _find_place(function: object) -> str:
    """Returns a sentence with the file, if Python knows one."""
    inside = _find_function(function)
    if inside is None:
        return ""
    code = getattr(inspect.unwrap(inside), "__code__", None)
    if not isinstance(code, types.CodeType):
        return ""
    return f" It is in {code.co_filename}, line {code.co_firstlineno}."
