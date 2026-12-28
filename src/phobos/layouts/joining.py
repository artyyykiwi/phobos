"""Makes one message of everything that somebody gives to a call."""

from collections.abc import Mapping
from typing import Any, Final, Unpack

import msgspec

from phobos import errors
from phobos import models
from phobos.layouts import embeds as embeds_lib
from phobos.layouts import messages
from phobos.layouts import places

_WORDS: Final = tuple(sorted(models.MessageParts.__optional_keys__))
_LISTS: Final = frozenset({"components", "embeds", "files"})
_EMPTY: Final = messages.Message()

_TEXTS: Final = frozenset({"content", "text"})
_ELSEWHERE: Final[Mapping[str, str]] = {
    "allowed_mentions": "mentions=",
    "attachments": "files=[...]",
    "avatar": "avatar_url=",
    "ephemeral": "private=True",
    "reference": "reply_to=",
    "reply": "reply_to=",
    "username": "name=",
    "view": "components=[...]",
}
"""What to write for the words of Discord and of other libraries."""


def join(
    message: str | embeds_lib.Embed | messages.Message,
    /,
    **parts: Unpack[models.MessageParts],
) -> messages.Message:
    """Joins a text, an embed or a message with more parts.

    Everything that sends does this first, so all calls take the same:

        layouts.join("The map", files=[file], components=[yes, no])

    Args:
        message: Text, a `layouts.Embed` or a `layouts.Message`.
        **parts: What else belongs to it, such as `embeds`. Lists come
            behind what the message has. All else can be there only
            once.

    Raises:
        errors.InvalidMessageError: This is no message, or something is
            there twice.
        ValueError: A word is none of `models.MessageParts`.
    """
    check_words("A message", parts)
    whole = _open(message)
    # None stands for a poll that is not there.
    given: dict[str, Any] = {
        word: value for word, value in parts.items() if value is not None
    }
    problems: list[str] = []
    for word, value in given.items():
        old = getattr(whole, word)
        if word not in _LISTS:
            if old != getattr(_EMPTY, word):
                problems.append(
                    f"{word}: the message has it already, so give it only once"
                )
        elif not places.is_list(value):
            problems.append(places.ask_for_list(word))
        elif places.is_list(old):  # `check` names a wrong one.
            given[word] = (*old, *value)
    if problems:
        raise errors.InvalidMessageError(problems)
    return msgspec.structs.replace(whole, **given) if given else whole


def check_words(call: str, parts: Mapping[str, object], *own: str) -> None:
    """Refuses a word that a call does not have.

    A call with `**parts` does this before `join`, which does not know
    what else the call takes.

    Args:
        call: Its name, such as `respond`.
        parts: What somebody gave to it by name.
        *own: The words that it has besides those of a message.

    Raises:
        ValueError: The text shows all words of the call.
    """
    words = (*own, *_WORDS)
    for word in parts:
        if word not in _WORDS:
            raise ValueError(
                f"There is no argument {word!r} here."
                f"{_advise(word, words)} {call} takes "
                f"{', '.join(words[:-1])} and {words[-1]}."
            )


def _advise(word: str, words: tuple[str, ...]) -> str:
    """Says what somebody means, if this is clear."""
    if word in _TEXTS:
        return f" Write the text itself, without {word}= before it."
    meant = _ELSEWHERE.get(word, "")
    if meant.partition("=")[0] in words:
        return f" Write {meant} instead."
    return errors.did_you_mean(word, words)


def _open(message: object) -> messages.Message:
    """Returns the message that somebody means.

    Raises:
        errors.InvalidMessageError: This is none.
    """
    if isinstance(message, messages.Message):
        return message
    if isinstance(message, str):
        return messages.Message(message)
    if isinstance(message, embeds_lib.Embed):
        return messages.Message(embeds=[message])
    wanted = "a text, a layouts.Embed or a layouts.Message"
    raise errors.InvalidMessageError(
        [
            f"message: {places.explain_kind(message, wanted)}. All else needs "
            "its name, such as files=[...]"
        ]
    )
