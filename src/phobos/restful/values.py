"""What people give a call, written the way Discord wants it."""

import base64
from collections.abc import Mapping, Sequence
import datetime
import re
from typing import Final
import urllib.parse

import msgspec

from phobos import models

type Maybe[T] = T | msgspec.UnsetType
"""A value that people can leave out. `None` is something else: it tells
Discord to delete what is there.
"""

_PICTURES: Final[Mapping[bytes, str]] = {
    rb"\x89PNG": "image/png",
    rb"\xff\xd8\xff": "image/jpeg",
    rb"GIF8": "image/gif",
    rb"RIFF....WEBP": "image/webp",
    rb"....ftypavi[fs]": "image/avif",
}
"""A pattern for the start of each kind of picture.

Discord promises the last two only for emojis. Where it does not take
them, it says so.
"""

_SOUNDS: Final[Mapping[bytes, str]] = {
    rb"OggS": "audio/ogg",
    rb"ID3": "audio/mpeg",
    # An MP3 without a title starts with a sound of any version.
    rb"\xff[\xe2\xe3\xf2\xf3\xfa\xfb]": "audio/mpeg",
}
"""The same for sounds."""


def given[T](**options: Maybe[T]) -> dict[str, T]:
    """Returns only the options that somebody gave.

    Raises:
        ValueError: A time has no time zone.
    """
    for name, value in options.items():
        # `models.RecurrenceRule` has times too.
        parts = (
            msgspec.structs.astuple(value)
            if isinstance(value, msgspec.Struct)
            else (value,)
        )
        if any(
            isinstance(part, datetime.datetime) and part.tzinfo is None
            for part in parts
        ):
            raise ValueError(
                f"The time in `{name}` has no time zone, so nobody knows "
                "which moment it means. `datetime.datetime.now(datetime.UTC)` "
                "has one."
            )
    return {
        name: value
        for name, value in options.items()
        if value is not msgspec.UNSET
    }


def snowflake(number: Maybe[int | None]) -> Maybe[models.Snowflake | None]:
    """Turns a number into an ID, which Discord wants as text."""
    return models.Snowflake(number) if isinstance(number, int) else number


def snowflakes(
    numbers: Maybe[Sequence[int] | None],
) -> Maybe[list[models.Snowflake] | None]:
    """Turns numbers into IDs."""
    if numbers is None or numbers is msgspec.UNSET:
        return numbers
    return [models.Snowflake(number) for number in numbers]


def trigger(
    metadata: Maybe[models.AutoModerationTriggerMetadata],
) -> Maybe[dict[str, object]]:
    """Writes the details of an AutoMod rule.

    Each kind of rule has its own fields. The empty ones of this kind
    come along, or nobody could empty a list. The empty ones of other
    kinds must not.
    """
    if metadata is msgspec.UNSET:
        return metadata
    empty: dict[str, object] = {}
    if metadata.presets:
        empty = {"allow_list": ()}
    elif metadata.keyword_filter or metadata.regex_patterns:
        empty = {"keyword_filter": (), "regex_patterns": (), "allow_list": ()}
    elif metadata.mention_total_limit is not None:
        empty = {"mention_raid_protection_enabled": False}
    return empty | {
        name: value
        for name, value in msgspec.structs.asdict(metadata).items()
        if value is not None and value is not False and value != ()
    }


def prompts(
    questions: Maybe[Sequence[models.OnboardingPrompt]],
) -> Maybe[list[object]]:
    """Writes the emoji of each answer the way Discord accepts it.

    Discord sends `emoji`, but it wants three fields back. If a bot
    reads the questions and sends them again, no emoji must get lost.
    """
    if questions is msgspec.UNSET:
        return questions
    return [
        msgspec.structs.asdict(question)
        | {"options": [_write_answer(answer) for answer in question.options]}
        for question in questions
    ]


def _write_answer(answer: models.OnboardingPromptOption) -> dict[str, object]:
    fields = msgspec.structs.asdict(answer)
    del fields["emoji"]
    if answer.emoji and not (answer.emoji_id or answer.emoji_name):
        fields["emoji_id"] = answer.emoji.id
        fields["emoji_name"] = answer.emoji.name
        fields["emoji_animated"] = answer.emoji.animated
    return fields


def commas(numbers: Maybe[Sequence[int]]) -> Maybe[str | Sequence[int]]:
    """Writes IDs in one text, as a few calls want them in the URL."""
    if not numbers:
        return numbers  # `calls.Call` says what is wrong with no IDs.
    return ",".join(str(number) for number in numbers)


def picture(data: Maybe[bytes | None]) -> Maybe[str | None]:
    """Writes a picture as text.

    Raises:
        ValueError: Discord cannot read this file.
    """
    return _write_file(
        data, _PICTURES, "a PNG, JPEG, GIF, WebP or AVIF picture"
    )


def sound(data: Maybe[bytes | None]) -> Maybe[str | None]:
    """Writes a sound as text.

    Raises:
        ValueError: Discord cannot read this file.
    """
    return _write_file(data, _SOUNDS, "an MP3 or Ogg sound")


def part(text: str) -> str:
    """Makes text safe for one part of a path.

    Raises:
        ValueError: With this text, it would be the path of another
            call.
    """
    if not text.strip("."):
        raise ValueError(f"{text!r} cannot be the name or code of anything.")
    return urllib.parse.quote(text, safe="")


def _write_file(
    data: Maybe[bytes | None], kinds: Mapping[bytes, str], wanted: str
) -> Maybe[str | None]:
    if data is None or data is msgspec.UNSET:
        return data
    for start, kind in kinds.items():
        if re.match(start, data, re.DOTALL):
            text = base64.b64encode(data).decode()
            return f"data:{kind};base64,{text}"
    raise ValueError(
        f"This is not {wanted}. Give the bytes of the file, such as "
        "`pathlib.Path(name).read_bytes()`."
    )
