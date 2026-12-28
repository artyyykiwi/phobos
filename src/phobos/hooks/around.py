"""Code that runs before and after a command."""

from collections.abc import AsyncGenerator, Callable
import contextlib
import inspect

from phobos import callables
from phobos import errors
from phobos import interactions

type Hook = Callable[
    [interactions.Context], contextlib.AbstractAsyncContextManager[object]
]
"""Opens something around one use of a command, and closes it after."""


def hook(
    function: Callable[[interactions.Context], AsyncGenerator[None]],
) -> Hook:
    """Makes a hook of a function with one `yield` in the middle.

    The part before `yield` runs before the command, and the part after
    it runs after the command. Put `yield` into `try` and `finally`, so
    that the second part also runs after an error. To refuse someone,
    raise `errors.CheckFailedError` before the `yield`.

    Hooks do not run for suggestions, while someone still types. So a
    rule about who may use a command belongs into a check.

    Raises:
        errors.CommandError: The function has no `yield` or no `async`.
    """
    if not inspect.isasyncgenfunction(function):
        raise errors.CommandError(
            f"{callables.get_name(function)} cannot be a hook. "
            "Write it with async def, and with one yield in the middle."
        )
    return contextlib.asynccontextmanager(function)
