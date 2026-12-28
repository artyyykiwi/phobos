"""Puts buttons and menus into rows, as Discord wants them."""

from collections.abc import Iterable
import itertools

from phobos import models
from phobos.layouts import limits


def arrange(
    parts: Iterable[models.Component],
) -> tuple[models.Component, ...]:
    """Makes the rows below a classic message.

    Neighbouring buttons share rows, and a menu gets a row alone. All
    else stays as it is, also a row that somebody has made.
    """
    rows: list[models.Component] = []
    for are_buttons, group in itertools.groupby(parts, _is_button):
        size = limits.ROW_PARTS if are_buttons else 1
        for some in itertools.batched(group, size):
            is_bare = are_buttons or isinstance(some[0], models.SelectMenu)
            rows += [models.ActionRow(components=some)] if is_bare else some
    return tuple(rows)


def _is_button(part: object) -> bool:
    return isinstance(part, models.Button)
