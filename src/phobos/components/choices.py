"""What a menu offers, and what somebody picked from it."""

from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import TypeGuard

from phobos import events
from phobos import models

type MenuChoices = Sequence[str | models.SelectOption] | Mapping[str, str]
"""What people can pick, such as `{"Red": "r"}` or `["red"]`.

A `models.SelectOption` in the list can also have a description and an
emoji, or be picked from the start.
"""


def list_options(choices: MenuChoices) -> tuple[models.SelectOption, ...]:
    """Turns `{"Red": "r"}` or `["red"]` into the lines of a menu.

    Raises:
        ValueError: These are no choices.
    """
    found: list[object] = []
    if isinstance(choices, Mapping):
        found += (_make_option(*pair) for pair in choices.items())
    elif is_list(choices):
        found += (
            _make_option(one, one) if isinstance(one, str) else one
            for one in choices
        )
    options = tuple(one for one in found if _is_option(one))
    # Type checkers find this too, but not everybody has one.
    if len(options) < len(found) or not (
        is_list(choices) or isinstance(choices, Mapping)
    ):
        raise ValueError(
            "choices must be a list of texts, or a dict such as "
            '{"Red": "r"}. A models.SelectOption can stand in the list too.'
        )
    return options


def check_defaults(
    options: Iterable[models.SelectOption], *, most: int
) -> None:
    """Refuses a menu that starts with more than people can pick.

    Raises:
        ValueError: Too many options have `default=True`.
    """
    picked = sum(option.default for option in options)
    if picked > most:
        raise ValueError(
            f"{picked} choices are picked from the start, but people can "
            f"pick only {most}. Remove default=True from the others."
        )


def find_picked[T](
    values: Iterable[str], found: Mapping[models.Snowflake, T]
) -> tuple[T, ...]:
    """Returns what belongs to some IDs, in the order of the person.

    Args:
        values: The IDs. What is not there stays out of the result.
        found: The objects behind them. Discord promises no order.
    """
    known = {str(key): each for key, each in found.items()}
    return tuple(known[value] for value in values if value in known)


def find_options(
    event: events.InteractionCreate,
) -> tuple[models.SelectOption, ...]:
    """Returns what the menu in the message offers.

    The message comes from Discord, so nobody could change it.
    """
    if event.message is not None:
        for part in _flatten(event.message.components):
            if (
                isinstance(part, models.StringSelect)
                and part.custom_id == event.data.custom_id
            ):
                return part.options
    return ()


def _flatten(parts: Iterable[models.Component]) -> Iterator[models.Component]:
    """Returns every part that a menu can be or stand in."""
    for part in parts:
        yield part
        if isinstance(part, models.ActionRow | models.Container):
            yield from _flatten(part.components)
        elif isinstance(part, models.Collapsible):
            for item in part.items:
                yield from _flatten(item.components)


def is_list(value: object) -> TypeGuard[Sequence[object]]:
    """Whether this is a list or a tuple. A text alone is none."""
    return isinstance(value, Sequence) and not isinstance(value, str)


def _make_option(label: str, value: str) -> models.SelectOption:
    return models.SelectOption(label=label, value=value)


def _is_option(value: object) -> TypeGuard[models.SelectOption]:
    """Whether this is a line for a menu, with a text for both names."""
    return (
        isinstance(value, models.SelectOption)
        and _is_text(value.label)
        and _is_text(value.value)
    )


def _is_text(value: object) -> bool:
    return isinstance(value, str)
