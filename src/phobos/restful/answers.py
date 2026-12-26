"""What the first answer to an interaction holds."""

from collections.abc import Mapping, Sequence
import enum

import msgspec

from phobos import layouts
from phobos import models
from phobos.restful import uploads

type Data = str | layouts.Message | models.Model | Mapping[str, object] | None
"""A message, or what another kind of answer needs."""


class Kind(enum.IntEnum):
    """Discord's numbers for the answers that need care."""

    MESSAGE = 4
    THINKING = 5
    UPDATE = 7
    """Changes the message with the button."""


class AnswerPayload(
    msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True
):
    """An answer as Discord's JSON."""

    type: int
    data: object = None


def write(kind: int, data: Data, *, private: bool) -> uploads.Body:
    """Puts an answer together.

    It refuses every mix in which a wish would get lost. So a private
    answer is never public, and a message always has safe mentions.

    Raises:
        ValueError: This kind cannot have such data, or be private.
        errors.InvalidMessageError: Discord would refuse the message.
    """
    files: Sequence[layouts.File] = ()
    payload: object = data
    match kind, data:
        case Kind.MESSAGE, str() | layouts.Message():
            message = uploads.prepare(data)
            payload = layouts.MessagePayload.new(message, private=private)
            files = message.files
        case Kind.UPDATE, str() | layouts.Message() if not private:
            message = uploads.prepare(data)
            payload = layouts.MessagePayload.edit(message)
            files = message.files
        case Kind.THINKING, None if private:
            payload = {"flags": layouts.PRIVATE_FLAG}
        case (Kind.MESSAGE | Kind.UPDATE, _) | (_, str() | layouts.Message()):
            raise _refuse(kind)
        case _ if private:
            raise _refuse(kind)
        case _:
            pass
    return uploads.Body.with_files(
        AnswerPayload(type=kind, data=payload), files
    )


def _refuse(kind: int) -> ValueError:
    return ValueError(
        f"An answer of kind {kind} cannot be like this. Kinds 4 and 7 need "
        "a message, which is text or a layouts.Message, and no other kind "
        "can have one. Only 4, and 5 without data, can be private."
    )
