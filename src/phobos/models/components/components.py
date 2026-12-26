"""The parts of messages and forms, such as text, pictures and buttons.

Menus are in `menus`, and the parts that only forms have are in `forms`.
"""

from collections.abc import Iterator, Mapping
import enum
import functools
from typing import Any, Self, cast, override

import msgspec

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.expressions import emojis


class ComponentType(enums.OpenEnum):
    """What kind of component it is.

    Each has a class with the same name, such as `StringSelect`.
    """

    ACTION_ROW = 1
    BUTTON = 2
    STRING_SELECT = 3
    TEXT_INPUT = 4
    USER_SELECT = 5
    ROLE_SELECT = 6
    MENTIONABLE_SELECT = 7
    CHANNEL_SELECT = 8
    SECTION = 9
    TEXT_DISPLAY = 10
    THUMBNAIL = 11
    MEDIA_GALLERY = 12
    FILE = 13
    SEPARATOR = 14
    CONTAINER = 17
    LABEL = 18
    FILE_UPLOAD = 19
    RADIO_GROUP = 21
    CHECKBOX_GROUP = 22
    CHECKBOX = 23
    COLLAPSIBLE = 24
    OVERFLOW_MENU = 25
    MENU_ACTION_ITEM = 26
    COLOR_PICKER = 28


class Component(base.Custom):
    """One part of a message or a form.

    msgspec asks this class to read a component, so a type that Discord
    added yesterday becomes an `UnknownComponent` and not an error.
    """

    __slots__ = ()

    @property
    def type(self) -> ComponentType:
        """What kind of component it is."""
        raise NotImplementedError

    @classmethod
    @override
    def from_json(cls, value: object) -> "Component":
        if not isinstance(value, dict):
            raise ValueError("Expected a component")
        data = cast("dict[str, Any]", value)
        kind = _find_kinds().get(data.get("type"))
        if kind is None:
            return UnknownComponent(data)
        try:
            return base.convert(data, kind)
        except msgspec.ValidationError as error:
            # msgspec adds the outer fields to the text of every error
            # but its own.
            raise ValueError(f"{error} in `{kind.__name__}`") from None


class UnknownComponent(Component):
    """A component that is newer than this version of Phobos.

    It goes back to Discord exactly as it came.
    """

    __slots__ = ("_data",)

    def __init__(self, data: Mapping[str, Any]) -> None:
        """Keeps the data."""
        self._data = data

    @property
    @override
    def type(self) -> ComponentType:
        """Discord's number for this kind of component, or 0."""
        number = self._data.get("type")
        return ComponentType(number if isinstance(number, int) else 0)

    @property
    def data(self) -> Mapping[str, Any]:
        """Everything that Discord sent."""
        return self._data

    @override
    def __repr__(self) -> str:
        return f"UnknownComponent(type={self.type})"

    @override
    def __eq__(self, other: object) -> bool:
        return isinstance(other, UnknownComponent) and self.data == other.data

    @override
    def __hash__(self) -> int:
        return hash(self.type)

    @classmethod
    @override
    def from_json(cls, value: object) -> Self:
        raise ValueError("Expected a component")

    @override
    def to_json(self) -> object:
        return self._data


# A component leaves out every field that still has its default. Some
# fields must always be there. They have a `default_factory`, so msgspec
# cannot see that nobody set them. For an empty list, that has to be a
# `lambda`: msgspec knows what `tuple` makes, and would leave it out.
class KnownComponent(
    base.Model,
    Component,
    frozen=True,
    kw_only=True,
    omit_defaults=True,
    tag_field="type",
):
    """A component with a class of its own, such as `Button`.

    It does not send a field that still has its default. So a class that
    extends one can add a method, but not change a default.
    """

    id: int | None = None
    """Its number in the message or the form.

    Discord counts for you if there is none. Messages from before the
    layouts have 0 everywhere.
    """

    @property
    @override
    def type(self) -> ComponentType:
        """What kind of component it is."""
        return ComponentType(cast("int", self.__struct_config__.tag))


@functools.cache
def _find_kinds() -> Mapping[object, type[Component]]:
    """Returns the class for each of Discord's numbers.

    The files with menus and forms import this one. So it cannot name
    their classes, and looks for them when the first component arrives.
    """
    return dict(_list_kinds(KnownComponent))


def _list_kinds(
    parent: type[KnownComponent],
) -> Iterator[tuple[object, type[Component]]]:
    for kind in parent.__subclasses__():
        # The last one wins. So if someone extends `Button`, messages
        # still have the normal one.
        yield from _list_kinds(kind)
        if kind.__struct_config__.tag is not None:
            yield kind.__struct_config__.tag, kind


class ActionRow(KnownComponent, frozen=True, kw_only=True, tag=1):
    """Up to five buttons and overflow menus, or one select menu."""

    components: tuple[Component, ...] = msgspec.field(
        default_factory=lambda: ()
    )


class ButtonStyle(enums.OpenEnum):
    """How a button looks, and what a click does.

    The first four look different, but they all tell the bot about the
    click.
    """

    PRIMARY = 1
    """Blue, for the one thing that most people want."""

    SECONDARY = 2
    """Grey, for everything else."""

    SUCCESS = 3
    """Green, to say yes or to finish something."""

    DANGER = 4
    """Red, for what nobody can undo."""

    LINK = 5
    """Opens the `url` of the button. The bot does not hear of it."""

    PREMIUM = 6
    """Sells the `sku_id` of the button. The bot does not hear of it."""


class Button(KnownComponent, frozen=True, kw_only=True, tag=2):
    """Something to click, in an `ActionRow` or beside a `Section`."""

    style: ButtonStyle = msgspec.field(
        default_factory=lambda: ButtonStyle.SECONDARY
    )
    label: str | None = None
    """Up to 80 characters. A premium button shows the price instead."""

    emoji: emojis.PartialEmoji | None = None
    """Shown before the label. A premium button cannot have one."""

    custom_id: str | None = None
    """Comes back with each click. 1 to 100 characters.

    Each button needs its own, except for links and premium buttons.
    """

    sku_id: snowflakes.Snowflake | None = None
    """What a premium button sells."""

    url: str | None = None
    """Where a link button goes, up to 512 characters."""

    disabled: bool = False
    """Whether nobody can click it."""


class TextDisplay(KnownComponent, frozen=True, kw_only=True, tag=10):
    """Text in a layout or a form. Markdown works as in a message."""

    content: str = msgspec.field(default_factory=str)
    """All texts of a message or a form have up to 4000 together."""


class MediaFlags(enum.IntFlag):
    """What Discord noticed about a picture or a file."""

    IS_ANIMATED = 1 << 0


class ContentScanMetadataFlags(enum.IntFlag):
    """What Discord found when it looked at a picture or a video."""

    IS_EXPLICIT_CONTENT = 1 << 0
    IS_GORE_CONTENT = 1 << 1
    IS_SELF_HARM_CONTENT = 1 << 2


class ContentScanMetadata(base.Model, frozen=True, kw_only=True):
    """The result after Discord looked for harmful pictures."""

    flags: ContentScanMetadataFlags = ContentScanMetadataFlags(0)
    """Empty if Discord found nothing."""


class Media(base.Model, frozen=True, kw_only=True, omit_defaults=True):
    """A picture on the web, or a file of the same message.

    A bot sets only the `url`. Discord fills in the rest.
    """

    url: str = msgspec.field(default_factory=str)
    """A web address, or `attachment://` and the name of the file."""

    id: snowflakes.Snowflake | None = None
    proxy_url: str | None = None
    """The same file, but from Discord's own servers."""

    height: int | None = None
    """In pixels. Only pictures and videos have a size."""

    width: int | None = None
    placeholder: str | None = None
    """A tiny, blurred picture to show first, as a ThumbHash."""

    placeholder_version: int | None = None
    content_type: str | None = None
    """What kind of file it is, such as `image/png`."""

    flags: MediaFlags = MediaFlags(0)
    content_scan_metadata: ContentScanMetadata | None = None
    """None while Discord has not looked at the file.

    That can take longer than the message. `events.MessageUpdate` then
    brings the result.
    """

    attachment_id: snowflakes.Snowflake | None = None
    """Only if someone uploaded the file with the message."""


class ThumbnailSize(enums.OpenEnum):
    """How large a small picture is. It is always a square.

    The responsive ones become smaller when there is little space, such
    as on a phone.
    """

    LARGE_RESPONSIVE = 0
    LARGE = 1
    MEDIUM_RESPONSIVE = 2
    MEDIUM = 3
    SMALL = 4


class Thumbnail(KnownComponent, frozen=True, kw_only=True, tag=11):
    """A small picture beside a `Section`. It cannot show a video."""

    media: Media
    description: str | None = None
    """For people who cannot see the picture, up to 1024 characters."""

    spoiler: bool = False
    """Whether it is hidden until someone clicks on it."""

    size: ThumbnailSize = ThumbnailSize.LARGE_RESPONSIVE


class Section(KnownComponent, frozen=True, kw_only=True, tag=9):
    """Up to three texts with something beside them."""

    components: tuple[Component, ...] = msgspec.field(
        default_factory=lambda: ()
    )
    accessory: Component | None = None
    """A picture, a button or an overflow menu. Discord wants one."""


class MediaGalleryItem(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """One picture in a gallery."""

    media: Media
    description: str | None = None
    """For people who cannot see the picture, up to 1024 characters."""

    spoiler: bool = False
    """Whether it is hidden until someone clicks on it."""


class MediaGallery(KnownComponent, frozen=True, kw_only=True, tag=12):
    """Up to ten large pictures or videos."""

    items: tuple[MediaGalleryItem, ...] = msgspec.field(
        default_factory=lambda: ()
    )


class File(KnownComponent, frozen=True, kw_only=True, tag=13):
    """A file of the message that people can download."""

    file: Media
    """Only `attachment://` and the name of the file works here."""

    spoiler: bool = False
    """Whether it is hidden until someone clicks on it."""

    name: str | None = None
    """Discord fills this in."""

    size: int | None = None
    """In bytes. Discord fills this in."""


class SeparatorSpacing(enums.OpenEnum):
    """How much space a separator leaves."""

    SMALL = 1
    LARGE = 2


class Separator(KnownComponent, frozen=True, kw_only=True, tag=14):
    """Space between two parts of a layout."""

    divider: bool = True
    """Whether there is a line to see."""

    spacing: SeparatorSpacing = SeparatorSpacing.SMALL


class Container(KnownComponent, frozen=True, kw_only=True, tag=17):
    """A box around other parts of a layout."""

    components: tuple[Component, ...] = msgspec.field(
        default_factory=lambda: ()
    )
    accent_color: int | None = None
    """The color of the bar at the side, such as `0x57F287`."""

    spoiler: bool = False
    """Whether it is hidden until someone clicks on it."""


class CollapsibleItem(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """A title that shows or hides what is below it."""

    label: str = msgspec.field(default_factory=str)
    """The title, 1 to 100 characters without Markdown."""

    description: str | None = None
    """Smaller text below it, 1 to 100 characters without Markdown."""

    expanded: bool = False
    """Whether it is open when people first see the message."""

    components: tuple[Component, ...] = msgspec.field(
        default_factory=lambda: ()
    )
    """At least one. A `Container` or a `Collapsible` cannot be here."""


class Collapsible(KnownComponent, frozen=True, kw_only=True, tag=24):
    """Up to ten titles that people open to read more.

    Each person opens and closes them alone. The bot does not hear of
    it.
    """

    items: tuple[CollapsibleItem, ...] = msgspec.field(
        default_factory=lambda: ()
    )
