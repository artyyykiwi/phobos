"""What people give a call, written the way Discord wants it."""

import base64
from collections.abc import Mapping, Sequence
import datetime
import re
from typing import Final
import urllib.parse

import msgspec

from phobos import models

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

_UPLOADED_EMOJI: Final = re.compile(r"<a?:(\w+:[0-9]+)>")
"""How Discord writes an emoji of a server into a message."""

_SOUNDS: Final[Mapping[bytes, str]] = {
    rb"OggS": "audio/ogg",
    rb"ID3": "audio/mpeg",
    # An MP3 without a title starts with a sound of any version.
    rb"\xff[\xe2\xe3\xf2\xf3\xfa\xfb]": "audio/mpeg",
}
"""The same for sounds."""

_FILES: Final[Mapping[bytes, str]] = {
    **_PICTURES,
    # A Lottie sticker. Other texts can start with a bracket too.
    rb"\s*\{\s*\"": "application/json",
}
"""The same for files in a form."""

_WHITE: Final = 0xFFFFFF
"""The largest number that is a color."""

_PERMISSIONS: Final = frozenset(
    {"allow", "deny", "permissions", "default_member_permissions"}
)
"""The fields with permissions, in everything that a bot sends."""

type _Data = dict[str, _Data] | list[_Data] | str | float | bool | None
"""What JSON can hold."""


def given[T](**options: models.Maybe[T]) -> dict[str, T]:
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


def number(value: int) -> str:
    """Writes an ID for a path.

    Raises:
        ValueError: This is no number, so the path could be the one of
            another call.
    """
    return f"{models.check_id(value):d}"


def snowflake(
    value: models.Maybe[int | None],
) -> models.Maybe[models.Snowflake | None]:
    """Turns a number into an ID, which Discord wants as text."""
    if value is None or value is msgspec.UNSET:
        return value
    return models.Snowflake(models.check_id(value))


def snowflakes(
    numbers: models.Maybe[Sequence[int] | None],
) -> models.Maybe[list[models.Snowflake] | None]:
    """Turns numbers into IDs."""
    if numbers is None or numbers is msgspec.UNSET:
        return numbers
    return [models.Snowflake(models.check_id(value)) for value in numbers]


def seconds(
    span: models.Maybe[int | datetime.timedelta],
) -> models.Maybe[int]:
    """Writes how far back a ban deletes messages.

    Raises:
        ValueError: This is no time.
    """
    if isinstance(span, datetime.timedelta):
        return int(span.total_seconds())
    if not _is_optional(span, int):
        raise ValueError(
            "delete_message_seconds needs a datetime.timedelta or a number "
            f"of seconds, but this is {type(span).__name__}."
        )
    return span


def end_of_timeout(
    moment: models.Maybe[datetime.datetime | None],
) -> models.Maybe[datetime.datetime | None]:
    """Lets only a moment through.

    Raises:
        ValueError: This is something else, such as a number of minutes.
    """
    if not _is_optional(moment, datetime.datetime):
        raise ValueError(
            "communication_disabled_until needs a datetime.datetime with a "
            f"time zone, but this is {type(moment).__name__}. "
            "member.timeout(...) takes a datetime.timedelta too."
        )
    return moment


def permissions(value: object) -> object:
    """Writes permissions as text, also those deep inside.

    Discord wants it so, because a program that reads JSON may round
    such a large number. msgspec writes them as numbers, and it asks
    nobody.

    Args:
        value: Permissions, or something with permissions in it, such as
            a command.
    """
    if value is None or value is msgspec.UNSET:
        return value
    if isinstance(value, int):
        return f"{value:d}"
    return _write_permissions(msgspec.json.decode(models.encode(value)))


def overwrites(
    exceptions: models.Maybe[Sequence[models.PermissionOverwrite] | None],
) -> object:
    """Writes the exceptions in a channel.

    Raises:
        ValueError: This is no list.
    """
    if isinstance(exceptions, Mapping | models.PermissionOverwrite):
        raise ValueError(
            "permission_overwrites is a list. Write "
            "[models.PermissionOverwrite.for_role(guild, deny=...)]."
        )
    return permissions(exceptions)


def trigger(
    metadata: models.Maybe[models.AutoModerationTriggerMetadata],
) -> models.Maybe[dict[str, object]]:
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
    questions: models.Maybe[Sequence[models.OnboardingPrompt]],
) -> models.Maybe[list[object]]:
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


def commas(
    numbers: models.Maybe[Sequence[int]],
) -> models.Maybe[str | Sequence[int]]:
    """Writes IDs in one text, as a few calls want them in the URL."""
    if not numbers:
        return numbers  # `calls.Call` says what is wrong with no IDs.
    return ",".join(map(number, numbers))


def texts(
    pairs: models.Maybe[Mapping[str, str | int | datetime.datetime] | None],
) -> models.Maybe[Mapping[str, str] | None]:
    """Writes the values for a linked role, which are always text.

    Raises:
        ValueError: A time has no time zone.
    """
    if pairs is None or pairs is msgspec.UNSET:
        return pairs
    written: dict[str, str] = {}
    for name, value in given(**pairs).items():
        if isinstance(value, datetime.datetime):
            written[name] = value.isoformat()
        elif isinstance(value, bool):
            written[name] = str(int(value))
        else:
            written[name] = str(value)
    return written


def picture(data: models.Maybe[bytes | None]) -> models.Maybe[str | None]:
    """Writes a picture as text.

    Raises:
        ValueError: Discord cannot read this file.
    """
    return _write_file(
        data, _PICTURES, "a PNG, JPEG, GIF, WebP or AVIF picture"
    )


def sound(data: models.Maybe[bytes | None]) -> models.Maybe[str | None]:
    """Writes a sound as text.

    Raises:
        ValueError: Discord cannot read this file.
    """
    return _write_file(data, _SOUNDS, "an MP3 or Ogg sound")


def kind_of_file(data: bytes) -> str:
    """Says what is in a file, for the form that holds it.

    Discord finds that out by itself for a message, but not for a
    sticker. It refuses a sticker that is just any file.
    """
    for start, kind in _FILES.items():
        if re.match(start, data, re.DOTALL):
            return kind
    return "application/octet-stream"


def part(text: str) -> str:
    """Makes text safe for one part of a path.

    Raises:
        ValueError: With this text, it would be the path of another
            call.
    """
    if not text.strip("."):
        raise ValueError(f"{text!r} cannot be the name or code of anything.")
    return urllib.parse.quote(text, safe="")


def emoji(text: str) -> str:
    """Writes an emoji for the path of a call.

    Discord takes only `name:id` there. People copy `<:name:id>` from a
    message, or write it with an f-string.
    """
    uploaded = _UPLOADED_EMOJI.fullmatch(text)
    return part(uploaded[1] if uploaded else text)


def role_colors(
    color: models.Maybe[int | None],
    colors: models.Maybe[models.RoleColors | None],
) -> models.Maybe[models.RoleColors | None]:
    """Joins the short and the long way to give a role its color.

    Raises:
        ValueError: Somebody used both, or one of them is no color.
    """
    if color is not msgspec.UNSET and colors is not msgspec.UNSET:
        raise ValueError(
            "Give only one of color= and colors=. The first one in "
            "models.RoleColors is the same as color=."
        )
    if _is_text_or_number(colors):
        raise ValueError(
            "colors= needs a models.RoleColors. For one color, write "
            "color=0xE74C3C."
        )
    if color is msgspec.UNSET:
        return colors
    if color is None:
        return None
    if not _is_color(color):
        raise ValueError(
            "color= needs a number such as 0xE74C3C, up to 0xFFFFFF."
        )
    return models.RoleColors(primary_color=color)


def _write_permissions(data: _Data) -> _Data:
    """Walks through plain data, and finds them by their names."""
    if isinstance(data, list):
        return [_write_permissions(one) for one in data]
    if not isinstance(data, dict):
        return data
    return {
        name: f"{value:d}"
        if name in _PERMISSIONS and isinstance(value, int)
        else _write_permissions(value)
        for name, value in data.items()
    }


def _is_optional(value: object, kind: type) -> bool:
    """Whether it is of this kind or left out.

    Type checkers can miss a mistake.
    """
    return isinstance(value, kind | msgspec.UnsetType | None)


def _is_text_or_number(value: object) -> bool:
    """Whether it is a color, and no object with colors."""
    return isinstance(value, str | int)


def _is_color(value: object) -> bool:
    """Whether Discord can show it. Type checkers can miss a mistake."""
    return isinstance(value, int) and 0 <= value <= _WHITE


def _is_file(value: object) -> bool:
    """Whether it holds bytes, and is no address or name of a file."""
    return isinstance(value, bytes | bytearray | memoryview)


def _write_file(
    data: models.Maybe[bytes | None], kinds: Mapping[bytes, str], wanted: str
) -> models.Maybe[str | None]:
    if data is None or data is msgspec.UNSET:
        return data
    if not _is_file(data):
        raise ValueError(
            f"This needs the bytes of {wanted}, but it is a "
            f"{type(data).__name__}. `await rest.download(url)` loads a "
            "file from Discord, and `pathlib.Path(name).read_bytes()` "
            "reads one of your own."
        )
    for start, kind in kinds.items():
        if re.match(start, data, re.DOTALL):
            text = base64.b64encode(data).decode()
            return f"data:{kind};base64,{text}"
    raise ValueError(
        f"This is not {wanted}. Give the bytes of the file, such as "
        "`pathlib.Path(name).read_bytes()`."
    )
