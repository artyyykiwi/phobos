"""What the first answer to an interaction holds."""

from collections.abc import Mapping, Sequence
import enum
from typing import Final, Unpack

import msgspec

from phobos import layouts
from phobos import models
from phobos.restful import uploads

type Data = (
    str
    | layouts.Embed
    | layouts.Message
    | models.Model
    | Mapping[str, object]
    | None
)
"""A message, or what another kind of answer needs."""


class Kind(enum.IntEnum):
    """Discord's numbers for the answers that need care."""

    MESSAGE = 4
    THINKING = 5
    UPDATE = 7
    """Changes the message with the button."""


_MESSAGES: Final = (Kind.MESSAGE, Kind.UPDATE)
"""The kinds that need a message. All others cannot have one."""


class AnswerPayload(
    msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True
):
    """An answer as Discord's JSON."""

    type: int
    data: object = None


def write(
    kind: int,
    data: Data,
    *,
    private: bool,
    **parts: Unpack[models.MessageParts],
) -> uploads.Body:
    """Puts an answer together.

    It refuses every mix in which a wish would get lost. So a private
    answer is never public, and a message always has safe mentions.

    Raises:
        ValueError: This kind cannot have such data, or be private.
        errors.InvalidMessageError: Discord would refuse the message.
    """
    files: Sequence[layouts.File] = ()
    payload: object = data
    if isinstance(data, str | layouts.Embed | layouts.Message):
        if kind not in _MESSAGES or (private and kind != Kind.MESSAGE):
            raise _refuse(kind)
        is_new = kind == Kind.MESSAGE
        message = uploads.prepare(
            data,
            parts,
            "private",
            call="create_answer",
            edits=None if is_new else "message",
        )
        files = message.files
        if is_new:
            payload = layouts.MessagePayload.new(message, private=private)
        else:
            payload = layouts.MessagePayload.edit(message)
    elif kind in _MESSAGES or parts:
        raise _refuse(kind)
    elif private:
        if kind != Kind.THINKING or data is not None:
            raise _refuse(kind)
        payload = {"flags": layouts.PRIVATE_FLAG}
    return uploads.Body.with_files(
        AnswerPayload(type=kind, data=payload), files
    )


def _refuse(kind: int) -> ValueError:
    return ValueError(
        f"An answer of kind {kind} cannot be like this. Kinds 4 and 7 need "
        "a message, which is text, a layouts.Embed or a layouts.Message, and "
        "no other kind can have one. Only 4, and 5 without data, can be "
        "private."
    )
