"""Gives functions a database, or any other value, by its type.

A function asks with `database: shared.Shared[Database]`. `Values` holds
what the bot shares, and opens what must be new for each call.
"""

from collections.abc import AsyncGenerator, Callable, Mapping
import contextlib
from typing import Any

from phobos import callables
from phobos import errors

type Shared[T] = T
"""A parameter that Phobos fills in. For type checkers, it is a `T`."""

type Opener[T] = Callable[[], contextlib.AbstractAsyncContextManager[T]]
"""A function that opens a value, and closes it after `async with`."""


class Values:
    """Everything that functions can ask for, by type."""

    def __init__(self) -> None:
        """Starts empty."""
        self._openers: dict[type, Opener[Any]] = {}
        self._advice: dict[type, str] = {}

    def put[T](self, kind: type[T], value: T) -> None:
        """Shares one value with everyone.

        Args:
            kind: The type that functions ask for.
            value: What they get. It replaces an earlier one.
        """
        self._openers[kind] = lambda: contextlib.nullcontext(value)

    def put_opener[T](self, kind: type[T], opener: Opener[T]) -> None:
        """Shares a value that opens and closes for each call.

        Args:
            kind: The type that functions ask for.
            opener: An async context manager without parameters. It sees
                the error when a call fails, but it cannot hide it.

        Raises:
            errors.SignatureError: The opener needs something, or it
                cannot stand behind `async with`.
        """
        name = callables.get_name(opener)
        if not callables.can_open(opener):
            raise errors.SignatureError(
                f"{name}: it opens nothing. Write it with async def and one "
                "yield, and put @contextlib.asynccontextmanager above it."
            )
        if problem := callables.find_problem(opener):
            raise errors.SignatureError(f"{name}: {problem}")
        self._openers[kind] = opener

    def explain(self, kind: type, text: str) -> None:
        """Says what to do as long as nobody shares a type.

        Without this, the errors say to call `share`.

        Args:
            kind: The type that functions ask for.
            text: What is missing, and what to write. It goes on after a
                comma, such as `the bot has no cache. Write ...`.
        """
        self._advice[kind] = text

    def list_missing(self, owner: str, needs: Mapping[str, type]) -> list[str]:
        """Returns one sentence for each value that nobody shared.

        Args:
            owner: Who asks, such as `/coins`.
            needs: The type for each parameter name.
        """
        return [
            f"{owner} wants {name!r}, but {self._advise(kind)}"
            for name, kind in needs.items()
            if kind not in self._openers
        ]

    @contextlib.asynccontextmanager
    async def open(
        self, needs: Mapping[str, type]
    ) -> AsyncGenerator[dict[str, Any]]:
        """Opens everything that one call needs, and closes it after.

        Two parameters of the same type get the same value.

        Args:
            needs: The type for each parameter name.

        Yields:
            The value for each parameter name.

        Raises:
            errors.NotSharedError: Nobody shared one of the types.
        """
        failure: BaseException | None = None
        async with contextlib.AsyncExitStack() as stack:
            try:
                opened = {
                    kind: await stack.enter_async_context(self._opener(kind)())
                    for kind in dict.fromkeys(needs.values())
                }
                yield {name: opened[kind] for name, kind in needs.items()}
            except BaseException as error:
                failure = error
                raise
        if failure is not None:
            # An opener that catches the error would hide a failed call,
            # or that a later opener failed.
            raise failure

    def _opener(self, kind: type) -> Opener[Any]:
        """Returns what opens this type."""
        if kind not in self._openers:
            text = self._advise(kind)
            raise errors.NotSharedError(text[0].upper() + text[1:])
        return self._openers[kind]

    def _advise(self, kind: type) -> str:
        """Says what is missing and how to share it."""
        name = kind.__name__
        return self._advice.get(
            kind, f"no {name} was shared. Call share({name}, ...) first."
        )
