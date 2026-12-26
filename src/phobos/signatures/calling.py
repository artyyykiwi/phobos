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
                Only the last one is compared with the function.
            named: The types of the values that come by their name.

        Raises:
            errors.SignatureError: Phobos could not call the function,
                or a parameter has another type.
        """
        signature = reading.read_handler(
            function, given=len(given), named=named
        )
        if not signature.accepts(given[-1]):
            names = " or ".join(kind.__name__ for kind in signature.takes)
            raise errors.SignatureError(
                f"{signature.name} gets {given[-1].__name__}, but its "
                f"parameter has the type {names}. Change it."
            )
        self.name: str = signature.name
        self.needs: Mapping[str, type] = signature.shared
        self._function = function

    async def call(
        self, values: shared_lib.Values, /, *given: object, **named: object
    ) -> Any:  # noqa: ANN401
        """Calls the function, and closes what was opened for it."""
        async with values.open(self.needs) as opened:
            return await self._function(*given, **named, **opened)
