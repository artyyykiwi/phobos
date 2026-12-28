"""What a command knows while somebody still types."""

from typing import Final, NoReturn, override

from phobos import errors
from phobos import interactions
from phobos import layouts

_NOT_YET: Final = (
    "Nobody can get an answer while they still type. Return the values to "
    "suggest, and answer in the command itself."
)


class SuggestionContext(interactions.InteractionContext):
    """Says who types, and where. It cannot send anything.

    Discord takes only suggestions at that moment, and would refuse all
    else without a clear reason.
    """

    @override
    async def send(
        self, message: layouts.Message, *, private: bool
    ) -> NoReturn:
        raise errors.CommandError(_NOT_YET)

    @override
    async def change(self, message: layouts.Message) -> NoReturn:
        raise errors.CommandError(_NOT_YET)

    @override
    async def delete(self) -> NoReturn:
        raise errors.CommandError(_NOT_YET)

    @override
    async def open_form(self, form: interactions.FormPayload) -> NoReturn:
        raise errors.CommandError(_NOT_YET)
