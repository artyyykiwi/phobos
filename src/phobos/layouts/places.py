"""Where each part of a message may stand."""

from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import Final

import msgspec

from phobos import models

CLASSIC: Final = "components"
LAYOUT: Final = "layouts.layout"

_BOX: Final = "layouts.box"
_FOLD: Final = "models.CollapsibleItem"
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
    models.ActionRow: _Rule(name=_ROW, places=(CLASSIC, LAYOUT, _BOX, _FOLD)),
    models.Button: _Rule(name="a button", places=(_ROW, _BESIDE)),
    models.ChannelSelect: _MENU,
    models.Collapsible: _Rule(
        name="models.Collapsible", places=(LAYOUT, _BOX)
    ),
    models.Container: _Rule(name=_BOX, places=(LAYOUT,)),
    models.MediaGallery: _Rule(name="a gallery", places=(LAYOUT, _BOX, _FOLD)),
    models.MentionableSelect: _MENU,
    models.RoleSelect: _MENU,
    models.Section: _Rule(name=_SECTION, places=(LAYOUT, _BOX, _FOLD)),
    models.Separator: _Rule(
        name="layouts.separator", places=(LAYOUT, _BOX, _FOLD)
    ),
    models.StringSelect: _MENU,
    models.TextDisplay: _Rule(
        name="layouts.text", places=(LAYOUT, _BOX, _FOLD, _SECTION)
    ),
    models.Thumbnail: _Rule(name="a small picture", places=(_BESIDE,)),
    models.UserSelect: _MENU,
}
"""A part that is not here may stand everywhere, because it is new."""

_FITTING: Final[Mapping[str, str]] = {
    CLASSIC: "layouts.row(...)",
    LAYOUT: "layouts.text(...)",
    _BOX: "layouts.text(...)",
    _FOLD: "layouts.text(...)",
    _SECTION: "layouts.text(...)",
    _ROW: "models.Button(...), or what `build` of a button or a menu returns",
    _BESIDE: "layouts.picture(...), or what `build` of a button returns",
}
"""What people can write in each place."""

_FUNCTIONS: Final = (LAYOUT, _BOX, _SECTION, _ROW)
"""They take one part after the other, and no list."""


def find(name: str, parts: Sequence[models.Component]) -> Iterator[Place]:
    """Finds this place, and every place inside its parts."""
    yield Place(name=name, parts=parts)
    for part in parts:
        if isinstance(part, models.ActionRow):
            yield from find(_ROW, part.components)
        elif isinstance(part, models.Container):
            yield from find(_BOX, part.components)
        elif isinstance(part, models.Collapsible):
            for item in part.items:
                yield from find(_FOLD, item.components)
        elif isinstance(part, models.Section):
            yield from find(_SECTION, part.components)
            if part.accessory is not None:
                yield from find(_BESIDE, (part.accessory,))


def check(places: Iterable[Place]) -> Iterator[str]:
    """Names every part in a wrong place, and what is no part."""
    for place in places:
        for part in place.parts:
            if not _is_part(part):
                yield _explain(part, place.name)
            rule = _RULES.get(type(part))
            if rule is not None and place.name not in rule.places:
                yield (
                    f"{rule.name} cannot stand in {place.name}, only in "
                    f"{_join(rule.places)}"
                )


def _is_part(value: object) -> bool:
    """Whether it is one. Type checkers can miss a mistake."""
    return isinstance(value, models.Component)


def _explain(value: object, place: str) -> str:
    """Says what to write where something is no part.

    The value itself can be private, so this names only its type.
    """
    kind = type(value).__name__
    if place in _FUNCTIONS and _is_several(value):
        return (
            f"{place} cannot hold {kind}. Write {place}(first, second), or "
            f"put a * in front of the {kind}"
        )
    return f"{place} cannot hold {kind}. Use parts such as {_FITTING[place]}"


def _is_several(value: object) -> bool:
    """Whether it is a list of parts, or something like it."""
    return isinstance(value, Iterable) and not isinstance(value, str | Mapping)


def _join(names: Sequence[str]) -> str:
    *others, last = names
    return f"{', '.join(others)} or {last}" if others else last
