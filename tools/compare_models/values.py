"""Checks one enum or flag class against the lists it stands for."""

from collections.abc import Iterator, Sequence
import enum

import msgspec

from compare_models import library
from compare_models import report
from compare_models import samples
from compare_models import shapes
from phobos import errors
from phobos import models


def check(
    name: str, kind: library.Members, lists: Sequence[shapes.Values]
) -> Iterator[report.Finding]:
    """Compares names and values, and tries one from tomorrow.

    Args:
        name: The class, as the file of objects calls it.
        kind: The class.
        lists: What Discord lists. Any of them may have a value.
    """

    def finding(
        field: str, problem: report.Problem, words: str, source: str
    ) -> report.Finding:
        return report.Finding(name, field, problem, words, source)

    ours = {member.value for member in kind.__members__.values()}
    names: dict[int | str, list[str]] = {}
    for one in lists:
        for row in one.rows:
            label = row.name or shapes.constant(str(row.value))
            if row.value == "":
                words = "Discord does not say the value"
                yield finding(label, report.Problem.UNREAD, words, one.address)
                continue
            if row.value not in names and row.value not in ours:
                yield finding(
                    label,
                    report.Problem.MISSING,
                    f"Discord: {label} = {row.value!r}",
                    one.address,
                )
            names.setdefault(row.value, []).extend(_names(row))
        if one.are_bits and not issubclass(kind, enum.Flag):
            words = "Discord joins these values, so it must be an IntFlag"
            yield finding(
                "(the class)", report.Problem.PLAIN, words, one.address
            )
    source = lists[0].address if lists else ""
    if issubclass(kind, enum.Flag) and not any(map(_can_be_bits, lists)):
        words = "Discord never joins these values, so it must be an OpenEnum"
        yield finding("(the class)", report.Problem.PLAIN, words, source)
    for label, member in kind.__members__.items():
        value: int | str = member.value
        if value not in names:
            words = f"Phobos: {label} = {value!r}"
            yield finding(label, report.Problem.INVENTED, words, source)
        elif names[value] and label not in names[value]:
            words = f"Discord: {names[value][0]} = {value!r}"
            yield finding(label, report.Problem.WRONG_NAME, words, source)
    if not _accepts_new_value(kind):
        words = "Discord adds values at any time, and this refuses them"
        yield finding("(a new value)", report.Problem.REFUSED, words, source)


def _can_be_bits(one: shapes.Values) -> bool:
    """Checks for bits, which the API description writes as numbers."""
    return one.are_bits or all(
        isinstance(row.value, int) and row.value.bit_count() == 1
        for row in one.rows
    )


def _names(row: shapes.Value) -> list[str]:
    """Returns the names that a member with this value may have."""
    names = [row.name] if row.name else []
    if isinstance(row.value, str):
        names.append(shapes.constant(row.value))
    return names


def _accepts_new_value(kind: library.Members) -> bool:
    new: int | str = samples.NUMBER_FROM_TOMORROW
    if issubclass(kind, enum.Flag):
        new = samples.BIT_FROM_TOMORROW
    elif any(isinstance(member.value, str) for member in kind):
        new = samples.TEXT_FROM_TOMORROW
    try:
        found = models.decode(msgspec.json.encode(new), kind)
    except errors.DecodeError:
        return False
    return bool(found.value == new)
