"""Splits what someone wrote after a command, and fills its options."""

from collections.abc import Iterable, Mapping, Sequence
import re
from typing import Any, Final, TypeGuard

from phobos import errors
from phobos import models
from phobos import options as options_lib

type Options = Mapping[str, options_lib.Option[Any]]

_QUOTES: Final = '"“”„'
"""Many phones write curly ones by themselves."""

_WORD: Final = re.compile(
    rf"[{_QUOTES}](?P<quoted>.*?)[{_QUOTES}](?!\S)|(?P<plain>[^{_QUOTES}]\S*)",
    re.DOTALL,
)
"""One word, or several in quotes. The last quote must end a word."""


_ONLY_IDS: Final[Mapping[models.OptionType, options_lib.Option[Any]]] = {
    models.OptionType.USER: options_lib.user(),
    models.OptionType.CHANNEL: options_lib.channel(),
    models.OptionType.ROLE: options_lib.role(),
}
"""What reads the text for a whole object."""


class Line:
    """What stands after the name of a command, from left to right.

    Only double quotes group words, and only when the first one starts a
    word. All other characters are ordinary, also `'` and a backslash.
    """

    def __init__(self, text: str) -> None:
        """Starts at the first word."""
        self._left = text.lstrip()

    @property
    def is_empty(self) -> bool:
        """Whether there is nothing more to read."""
        return not self._left

    def take_word(self) -> str:
        """Takes one word, or what stands between two quotes.

        Raises:
            ValueError: The second quote is missing.
        """
        found = _WORD.match(self._left)
        if found is None:
            raise ValueError("The second quote is missing")
        self._left = self._left[found.end() :].lstrip()
        return found["quoted"] or found["plain"] or ""

    def take_rest(self) -> str:
        """Takes everything, exactly as it was written."""
        rest, self._left = self._left, ""
        return rest


def read_all(
    options: Options,
    text: str,
    files: Iterable[models.Attachment],
    mentions: Iterable[models.MentionedUser] = (),
) -> dict[str, Any]:
    """Returns the values for one use of a command.

    The words go to the options in the order in which Discord shows
    them, and so do the files. An empty pair of quotes leaves an option
    out. If the last one is text, it takes the rest of the message.

    Args:
        options: What the command asks for.
        text: What stands after the name of the command.
        files: The files on the message. It may have more than needed.
        mentions: The people whom the message mentions.

    Raises:
        errors.BadValueError: Something is missing, does not fit, or is
            too much. The text is for the person, and it never repeats
            what they wrote.
    """
    line = Line(text)
    waiting = iter(files)
    last = [name for name in options if not _is_file(options[name])][-1:]
    values: dict[str, Any] = {}
    for name, option in options.items():
        if _is_file(option):
            if (file := next(waiting, None)) is not None:
                values[name] = option.read(name, file)
            elif option.is_required:
                raise errors.BadValueError(
                    f"`{name}` is missing. Attach a file."
                )
        elif written := _take(line, name, option, is_last=name in last):
            values[name] = _parse(name, option, written, mentions)
        elif option.is_required:
            raise errors.BadValueError(f"`{name}` is missing.")
    if not line.is_empty:
        raise errors.BadValueError("There are too many words.")
    return values


def write_usage(path: Sequence[str], options: Options) -> str:
    """Shows how to write a command, such as `play <song> [volume]`.

    Args:
        path: The names of its groups, and its own.
        options: What it asks for. Square brackets mark what people may
            leave out.
    """
    parts = [
        f"<{name}>" if option.is_required else f"[{name}]"
        for name, option in options.items()
    ]
    return " ".join([*path, *parts])


def _take(
    line: Line, name: str, option: options_lib.Option[Any], *, is_last: bool
) -> str:
    """Returns what someone wrote for one option, or nothing."""
    if line.is_empty:
        return ""
    if is_last and option.kind is models.OptionType.STRING:
        rest = line.take_rest()
        bare = rest.strip(_QUOTES)
        # Quotes belong to free text, but not to a choice or a time.
        is_free = not _has_choices(option) and not _is_duration(option)
        return rest if bare and is_free else bare
    try:
        return line.take_word()
    except ValueError:
        raise errors.BadValueError(
            f"`{name}` starts with a quote, but it does not end with one."
        ) from None


def _parse(
    name: str,
    option: options_lib.Option[Any],
    written: str,
    mentions: Iterable[models.MentionedUser],
) -> object:
    """Returns the value for one option, or the member behind it.

    For any other whole object, this is only its ID. To ask Discord for
    the object is the work of `places`.
    """
    if not isinstance(option, options_lib.WholeOption):
        return option.parse(name, written)
    number = _ONLY_IDS.get(option.kind, option).parse(name, written)
    if not isinstance(option, options_lib.MemberOption):
        return number
    for person in mentions:
        # Discord sends the member only with a mention.
        if person.id == number and person.member is not None:
            return person.member
    raise errors.BadValueError(
        f"`{name}` must be a mention of someone who is in this server."
    )


def _is_duration(option: options_lib.Option[Any]) -> bool:
    return isinstance(option, options_lib.DurationOption)


def _is_file(option: options_lib.Option[Any]) -> bool:
    return option.kind is models.OptionType.ATTACHMENT


def _has_choices(option: options_lib.Option[Any]) -> bool:
    """Whether people can only pick from a list."""
    return _can_have_choices(option) and bool(option.choices)


def _can_have_choices(
    option: options_lib.Option[Any],
) -> TypeGuard[options_lib.ChoiceOption[Any]]:
    return isinstance(option, options_lib.ChoiceOption)
