"""Calls a function that asks for shared values."""

from collections.abc import Mapping
from typing import Any

from phobos import errors
from phobos import shared as shared_lib
from phobos.signatures import functions
from phobos.signatures import reading


class SharedFunction:
    """A function that takes some values, and shared ones after them."""

    def __init__(
        self,
        function: functions.Function,
        *,
        given: tuple[type, ...],
        named: Mapping[str, object] = {},
    ) -> None:
        """Reads the function once, so a call costs nothing extra.

        Args:
            function: An `async def`.
            given: The types of the values that every call passes in.
                All but the first are compared with the function. The
                first is the context, and its type may exist only for
                type checkers.
            named: The types of the values that come by their name.

        Raises:
            errors.SignatureError: Phobos could not call the function,
                or a parameter has another type.
        """
        opened = functions.OpenFunction(function)
        before, after = opened.split(len(given))
        self.name: str = opened.name
        self.needs: Mapping[str, type] = reading.read_needs(
            opened, after, named
        )
        # A parameter such as `*values` takes the last values together.
        before += before[-1:] * (len(given) - len(before))
        for parameter, kind in zip(before[1:], given[1:], strict=True):
            takes = opened.read_classes(parameter)
            if not reading.accepts(takes, kind):
                names = " or ".join(each.__name__ for each in takes)
                raise errors.SignatureError(
                    f"{self.name} gets {kind.__name__}, but its parameter "
                    f"has the type {names}. Change it."
                )
        self._function = function

    async def call(
        self, values: shared_lib.Values, /, *given: object, **named: object
    ) -> Any:  # noqa: ANN401
        """Calls the function, and closes what was opened for it."""
        async with values.open(self.needs) as opened:
            return await self._function(*given, **named, **opened)
