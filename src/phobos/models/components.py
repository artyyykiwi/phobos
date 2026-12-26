"""The parts of a message that people can use, such as buttons."""

from collections.abc import Mapping
from typing import Any, Final, Self, cast, override

from phobos.models import base
from phobos.models import enums
from phobos.models import snowflakes


class Component(base.Custom):
    """One part of a message.

    msgspec asks this class to read a component, so a type that Discord
    added yesterday becomes an `UnknownComponent` and not an error.
    """

    __slots__ = ()

    @classmethod
    @override
    def from_json(cls, value: object) -> "Component":
        if not isinstance(value, dict):
            raise ValueError("Expected a component")
        data = cast("dict[str, Any]", value)
        kind = _KINDS.get(data.get("type"))
        if kind is None:
            return UnknownComponent(data)
        return base.convert(data, kind)


class UnknownComponent(Component):
    """A component that is newer than this version of Phobos.

    It goes back to Discord exactly as it came.
    """

    __slots__ = ("_data",)

    def __init__(self, data: Mapping[str, Any]) -> None:
        """Keeps the data."""
        self._data = data

    @property
    def type(self) -> int:
        """Discord's number for this kind of component, or 0."""
        number = self._data.get("type")
        return number if isinstance(number, int) else 0

    @property
    def data(self) -> Mapping[str, Any]:
        """Everything that Discord sent."""
        return self._data

    @override
    def __repr__(self) -> str:
        return f"UnknownComponent(type={self.type})"

    @classmethod
    @override
    def from_json(cls, value: object) -> Self:
        raise ValueError("Expected a component")

    @override
    def to_json(self) -> object:
        return self._data


class ButtonStyle(enums.OpenEnum):
    """How a button looks."""

    PRIMARY = 1
    SECONDARY = 2
    SUCCESS = 3
    DANGER = 4
    LINK = 5
    PREMIUM = 6


class PartialEmoji(base.Model, frozen=True, kw_only=True):
    """A normal emoji, or one that a server made."""

    id: snowflakes.Snowflake | None = None
    """Missing for a normal emoji. Then `name` is the emoji itself."""

    name: str | None = None
    animated: bool = False


class ActionRow(
    base.Model, Component, frozen=True, kw_only=True, tag_field="type", tag=1
):
    """Up to five buttons, or one menu, next to each other."""

    components: tuple[Component, ...] = ()


class Button(
    base.Model, Component, frozen=True, kw_only=True, tag_field="type", tag=2
):
    """Something to click."""

    style: ButtonStyle = ButtonStyle.SECONDARY
    label: str | None = None
    emoji: PartialEmoji | None = None
    custom_id: str | None = None
    url: str | None = None
    disabled: bool = False


class TextDisplay(
    base.Model,
    Component,
    frozen=True,
    kw_only=True,
    tag_field="type",
    tag=10,
    omit_defaults=True,
):
    """Text in a layout."""

    content: str = ""


class Media(base.Model, frozen=True, kw_only=True):
    """A picture on the web, or a file of the same message."""

    url: str = ""
    """A web address, or `attachment://` and the name of the file."""


class Thumbnail(
    base.Model,
    Component,
    frozen=True,
    kw_only=True,
    tag_field="type",
    tag=11,
    omit_defaults=True,
):
    """A small picture beside a section."""

    media: Media
    description: str | None = None
    spoiler: bool = False


class Section(
    base.Model,
    Component,
    frozen=True,
    kw_only=True,
    tag_field="type",
    tag=9,
    omit_defaults=True,
):
    """Up to three texts with something beside them."""

    components: tuple[Component, ...] = ()
    accessory: Component | None = None
    """A picture or a button."""


class MediaGalleryItem(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """One picture in a gallery."""

    media: Media
    description: str | None = None
    spoiler: bool = False


class MediaGallery(
    base.Model, Component, frozen=True, kw_only=True, tag_field="type", tag=12
):
    """Up to ten large pictures."""

    items: tuple[MediaGalleryItem, ...] = ()


class Separator(
    base.Model,
    Component,
    frozen=True,
    kw_only=True,
    tag_field="type",
    tag=14,
    omit_defaults=True,
):
    """Space between two parts of a layout."""

    divider: bool = True
    """Whether there is a line to see."""

    spacing: int = 1
    """1 is small, and 2 is large."""


class Container(
    base.Model,
    Component,
    frozen=True,
    kw_only=True,
    tag_field="type",
    tag=17,
    omit_defaults=True,
):
    """A box around other parts of a layout."""

    components: tuple[Component, ...] = ()
    accent_color: int | None = None
    spoiler: bool = False


_KINDS: Final[Mapping[object, type[Component]]] = {
    kind.__struct_config__.tag: kind
    for kind in (
        ActionRow,
        Button,
        Section,
        TextDisplay,
        Thumbnail,
        MediaGallery,
        Separator,
        Container,
    )
}
