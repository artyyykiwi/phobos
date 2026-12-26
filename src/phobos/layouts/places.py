"""Where each part of a message may stand."""

from collections.abc import Iterable, Iterator, Sequence
from typing import Final

import msgspec

from phobos import models

CLASSIC: Final = "components"
LAYOUT: Final = "layouts.layout"

_BOX: Final = "layouts.box"
_ROW: Final = "layouts.row"
_SECTION: Final = "layouts.section"
_BESIDE: Final = "layouts.section(beside=...)"


class Place(msgspec.Struct, frozen=True, kw_only=True):
    """One spot in a message, with the parts that stand in it."""

    name: str
    parts: Sequence[models.Component]


class _Rule(msgspec.Struct, frozen=True, kw_only=True):
    """What Discord allows for one kind of part."""

    name: str
    """What people call this part."""

    places: tuple[str, ...]


_MENU: Final = _Rule(name="a menu", places=(_ROW,))

_RULES: Final[dict[type[models.Component], _Rule]] = {
    models.ActionRow: _Rule(name=_ROW, places=(CLASSIC, LAYOUT, _BOX)),
    models.Button: _Rule(name="a button", places=(_ROW, _BESIDE)),
    models.ChannelSelect: _MENU,
    models.Container: _Rule(name=_BOX, places=(LAYOUT,)),
    models.MediaGallery: _Rule(name="a gallery", places=(LAYOUT, _BOX)),
    models.MentionableSelect: _MENU,
    models.RoleSelect: _MENU,
    models.Section: _Rule(name=_SECTION, places=(LAYOUT, _BOX)),
    models.Separator: _Rule(name="layouts.separator", places=(LAYOUT, _BOX)),
    models.StringSelect: _MENU,
    models.TextDisplay: _Rule(
        name="layouts.text", places=(LAYOUT, _BOX, _SECTION)
    ),
    models.Thumbnail: _Rule(name="a small picture", places=(_BESIDE,)),
    models.UserSelect: _MENU,
}
"""A part that is not here may stand everywhere, because it is new."""


def find(name: str, parts: Sequence[models.Component]) -> Iterator[Place]:
    """Finds this place, and every place inside its parts."""
    yield Place(name=name, parts=parts)
    for part in parts:
        match part:
            case models.ActionRow():
                yield from find(_ROW, part.components)
            case models.Container():
                yield from find(_BOX, part.components)
            case models.Section():
                yield from find(_SECTION, part.components)
                if part.accessory is not None:
                    yield from find(_BESIDE, (part.accessory,))
            case _:
                pass


def check(places: Iterable[Place]) -> Iterator[str]:
    """Names every part that stands in a wrong place."""
    for place in places:
        for part in place.parts:
            rule = _RULES.get(type(part))
            if rule is not None and place.name not in rule.places:
                yield (
                    f"{rule.name} cannot stand in {place.name}, only in "
                    f"{_join(rule.places)}"
                )


def _join(names: Sequence[str]) -> str:
    *others, last = names
    return f"{', '.join(others)} or {last}" if others else last
