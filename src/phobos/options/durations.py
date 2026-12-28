"""Spans of time, which people write as `2h30m`."""

import datetime
import re
from typing import Final, override

from phobos import models
from phobos.options import base

_NOTHING: Final = datetime.timedelta()
_LONGEST: Final = datetime.timedelta(days=365_000)
"""A command may add it to today, and the calendar ends in 9999."""

_UNITS: Final = {"w": 604_800, "d": 86_400, "h": 3_600, "m": 60, "s": 1}
"""How many seconds each one has."""

_PART: Final = re.compile(r"([0-9]+)\s*([wdhms])\s*")
_ALL: Final = re.compile(rf"(?:{_PART.pattern})+")


class DurationOption(
    base.Option[datetime.timedelta], frozen=True, kw_only=True
):
    """How long something takes. For Discord, it is text."""

    kind = models.OptionType.STRING
    maker = "duration"
    wanted = "a time such as 10m, 2h30m or 1d"

    min_value: datetime.timedelta | None = None
    max_value: datetime.timedelta | None = None

    @override
    def __post_init__(self) -> None:
        low, high = self.min_value, self.max_value
        for name, limit in (("min_value", low), ("max_value", high)):
            if limit is not None and not _is_limit(limit):
                raise ValueError(
                    f"{name} must be a datetime.timedelta of whole seconds, "
                    "longer than nothing and shorter than 1000 years."
                )
        if low is not None and high is not None and low > high:
            raise ValueError("min_value is larger than max_value.")
        super().__post_init__()

    @override
    def from_json(self, value: object) -> datetime.timedelta:
        if isinstance(value, str):
            return self.from_text(value)
        # A default comes as it is. It can be nothing at all.
        if not isinstance(value, datetime.timedelta) or value < _NOTHING:
            raise ValueError("Expected a time")
        return value

    @override
    def from_text(self, text: str) -> datetime.timedelta:
        text = text.strip().lower()
        if not _ALL.fullmatch(text):
            raise ValueError("Expected numbers with units")
        parts = _PART.findall(text)
        if len({unit for _, unit in parts}) < len(parts):
            # Nobody knows which one of `5m 10m` they meant.
            raise ValueError("Expected each unit once")
        value = datetime.timedelta(
            seconds=sum(int(size) * _UNITS[unit] for size, unit in parts)
        )
        if not _NOTHING < value <= _LONGEST:
            raise ValueError("Expected more than nothing, and no ages")
        return value

    @override
    def find_problem(self, value: datetime.timedelta) -> str | None:
        if self.min_value is not None and value < self.min_value:
            return f"must be at least {_write(self.min_value)}"
        if self.max_value is not None and value > self.max_value:
            return f"can be at most {_write(self.max_value)}"
        return None


def _is_limit(value: object) -> bool:
    """Whether people could enter this. Type checkers can miss it."""
    return (
        isinstance(value, datetime.timedelta)
        and _NOTHING < value <= _LONGEST
        and not value.microseconds
    )


def _write(value: datetime.timedelta) -> str:
    """Writes a time as people do, such as `2h30m`."""
    left = int(value.total_seconds())
    text = ""
    for unit, size in _UNITS.items():
        if unit != "w":  # `28d` is easier to read than `4w`.
            count, left = divmod(left, size)
            text += f"{count}{unit}" if count else ""
    return text
