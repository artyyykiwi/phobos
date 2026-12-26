"""One class for each kind of option."""

import math
import re
import textwrap
from typing import ClassVar, Final, override

import msgspec

from phobos import errors
from phobos import models
from phobos.options import base
from phobos.options import ids

_MOST_CHOICES = 25
_LONGEST_CHOICE = 100
_LONGEST_TEXT = 6000
_LONGEST_LIST = 1500  # The answer must fit into one message of 2000.
_YES: Final = frozenset({"yes", "y", "true", "on", "1"})
_NO: Final = frozenset({"no", "n", "false", "off", "0"})
_LARGEST_ID = 2**64 - 1


class ChoiceOption[T: str | int | float](
    base.Option[T], frozen=True, kw_only=True
):
    """An option that can offer values to pick from."""

    choices: tuple[models.CommandChoice[T], ...] = ()
    """If there are any, people cannot enter anything else."""

    autocomplete: bool = False
    """Whether the command suggests values while someone types."""

    @override
    def __post_init__(self) -> None:
        if self.choices and self.autocomplete:
            raise ValueError(
                "Discord allows choices or autocomplete, not both. "
                "Remove one of them."
            )
        if len(self.choices) > _MOST_CHOICES:
            raise ValueError(
                f"{len(self.choices)} choices are too many. Discord allows "
                f"{_MOST_CHOICES}. Use autocomplete=True for more."
            )
        if len({choice.name for choice in self.choices}) < len(self.choices):
            raise ValueError("Two choices have the same name. Rename one.")
        for choice in self.choices:
            longest = max(len(choice.name), len(str(choice.value)))
            if not choice.name or longest > _LONGEST_CHOICE:
                raise ValueError(
                    "The name and the value of a choice can have 1 to "
                    f"{_LONGEST_CHOICE} characters."
                )
            self._check(choice.name, choice.value)
        super().__post_init__()

    @override
    def parse(self, name: str, text: str) -> T:
        if not self.choices:
            return super().parse(name, text)
        # People may write what they see or what the command gets, and
        # they may ignore capitals. The closest match wins.
        known = {str(each.value).casefold(): each for each in self.choices}
        known |= {each.name.casefold(): each for each in self.choices}
        known |= {each.name: each for each in self.choices}
        found = known.get(text) or known.get(text.casefold())
        if found is None:
            raise errors.BadValueError(f"`{name}` {self._one_of_these}.")
        return self.from_json(found.value)

    @override
    def find_problem(self, value: T) -> str | None:
        if self.choices and value not in [each.value for each in self.choices]:
            return self._one_of_these
        return None

    @override
    def to_model(self, name: str) -> models.CommandOption:
        return msgspec.structs.replace(
            super().to_model(name),
            choices=self.choices,
            autocomplete=self.autocomplete,
        )

    @property
    def _one_of_these(self) -> str:
        """The sentence for a value that is not in the list."""
        names = ", ".join(choice.name for choice in self.choices)
        some = textwrap.shorten(names, _LONGEST_LIST, placeholder=" ...")
        return f"must be one of these: {some}"


class StringOption(ChoiceOption[str], frozen=True, kw_only=True):
    """Any text."""

    kind = models.OptionType.STRING
    wanted = "text"

    max_length: int | None = None

    @override
    def __post_init__(self) -> None:
        if (
            self.max_length is not None
            and not 1 <= self.max_length <= _LONGEST_TEXT
        ):
            raise ValueError(f"max_length must be 1 to {_LONGEST_TEXT}.")
        super().__post_init__()

    @override
    def from_json(self, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("Expected text")
        return value

    @override
    def from_text(self, text: str) -> str:
        return text

    @override
    def find_problem(self, value: str) -> str | None:
        if self.max_length is not None and len(value) > self.max_length:
            return f"can have at most {self.max_length} characters"
        return super().find_problem(value)

    @override
    def to_model(self, name: str) -> models.CommandOption:
        return msgspec.structs.replace(
            super().to_model(name), max_length=self.max_length
        )


class RangeOption[T: float](ChoiceOption[T], frozen=True, kw_only=True):
    """A number between two others."""

    largest: ClassVar[int]
    """Discord accepts nothing further from zero than this."""

    min_value: T | None = None
    max_value: T | None = None

    @override
    def __post_init__(self) -> None:
        low, high = self.min_value, self.max_value
        for name, limit in (("min_value", low), ("max_value", high)):
            if limit is not None:
                # An option without limits takes all that Discord does.
                type(self)()._check(name, limit)
        if low is not None and high is not None and low > high:
            raise ValueError("min_value is larger than max_value.")
        super().__post_init__()

    @override
    def find_problem(self, value: T) -> str | None:
        low: float = -self.largest
        high: float = self.largest
        if self.min_value is not None:
            low = self.min_value
        if self.max_value is not None:
            high = self.max_value
        if value < low:
            return f"must be at least {low}"
        if value > high:
            return f"can be at most {high}"
        return super().find_problem(value)

    @override
    def to_model(self, name: str) -> models.CommandOption:
        return msgspec.structs.replace(
            super().to_model(name),
            min_value=self.min_value,
            max_value=self.max_value,
        )


class IntegerOption(RangeOption[int], frozen=True, kw_only=True):
    """A whole number."""

    kind = models.OptionType.INTEGER
    wanted = "a whole number"
    largest = 2**53 - 1

    @override
    def from_json(self, value: object) -> int:
        # In Python, `True` is a number too.
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError("Expected a whole number")
        return value

    @override
    def from_text(self, text: str) -> int:
        return int(text)


class NumberOption(RangeOption[float], frozen=True, kw_only=True):
    """A number that may have decimals."""

    kind = models.OptionType.NUMBER
    wanted = "a number"
    largest = 2**53

    @override
    def from_json(self, value: object) -> float:
        if not isinstance(value, int | float) or isinstance(value, bool):
            raise ValueError("Expected a number")
        # For Python, `nan` is a number, and it passes every limit.
        if not math.isfinite(value):
            raise ValueError("Expected a number")
        return float(value)

    @override
    def from_text(self, text: str) -> float:
        return self.from_json(float(text))


class BooleanOption(base.Option[bool], frozen=True, kw_only=True):
    """Yes or no."""

    kind = models.OptionType.BOOLEAN
    wanted = "yes or no"

    @override
    def from_json(self, value: object) -> bool:
        if not isinstance(value, bool):
            raise ValueError("Expected yes or no")
        return value

    @override
    def from_text(self, text: str) -> bool:
        word = text.casefold()
        if word not in _YES | _NO:
            raise ValueError("Expected yes or no")
        return word in _YES


class UserOption(base.Option[ids.UserId], frozen=True, kw_only=True):
    """A person."""

    kind = models.OptionType.USER
    wanted = "a person"

    @override
    def from_json(self, value: object) -> ids.UserId:
        return ids.UserId.from_json(value)

    @override
    def from_text(self, text: str) -> ids.UserId:
        return ids.UserId(_find_id(r"<@!?([0-9]+)>", text))


class MemberOption(base.Option[models.Member], frozen=True, kw_only=True):
    """A person, with everything that the server knows about them."""

    kind = models.OptionType.USER
    wanted = "a person from this server"

    @override
    def from_json(self, value: object) -> models.Member:
        # Discord sends an ID here, and the member beside it. For
        # somebody who is not in the server there is no member.
        if not isinstance(value, models.Member):
            raise ValueError("Expected a member")
        return value

    @override
    def from_text(self, text: str) -> models.Member:
        raise ValueError("Text is not a member")


class ChannelOption(base.Option[ids.ChannelId], frozen=True, kw_only=True):
    """A channel."""

    kind = models.OptionType.CHANNEL
    wanted = "a channel"

    @override
    def from_json(self, value: object) -> ids.ChannelId:
        return ids.ChannelId.from_json(value)

    @override
    def from_text(self, text: str) -> ids.ChannelId:
        return ids.ChannelId(_find_id(r"<#([0-9]+)>", text))


class RoleOption(base.Option[ids.RoleId], frozen=True, kw_only=True):
    """A role."""

    kind = models.OptionType.ROLE
    wanted = "a role"

    @override
    def from_json(self, value: object) -> ids.RoleId:
        return ids.RoleId.from_json(value)

    @override
    def from_text(self, text: str) -> ids.RoleId:
        return ids.RoleId(_find_id(r"<@&([0-9]+)>", text))


class AttachmentOption(
    base.Option[models.Attachment], frozen=True, kw_only=True
):
    """A file."""

    kind = models.OptionType.ATTACHMENT
    wanted = "a file"

    @override
    def from_json(self, value: object) -> models.Attachment:
        # Discord sends an ID here, and the file itself beside it.
        if not isinstance(value, models.Attachment):
            raise ValueError("Expected a file")
        return value

    @override
    def from_text(self, text: str) -> models.Attachment:
        raise ValueError("Text is not a file")


def _find_id(mention: str, text: str) -> int:
    """Finds the ID in a mention. A bare ID is fine too."""
    match = re.fullmatch(mention, text) or re.fullmatch(r"([0-9]+)", text)
    if match is None or not 0 < (found := int(match[1])) <= _LARGEST_ID:
        raise ValueError("Expected a mention or an ID")
    return found
