"""Menus in messages and forms."""

import msgspec

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.channels import channels
from phobos.models.components import components as components_lib
from phobos.models.expressions import emojis


class SelectMenu(
    components_lib.KnownComponent, frozen=True, kw_only=True, tag=False
):
    """What every menu has where people pick something.

    In a message it stands alone in an `ActionRow`, and in a form it
    stands in a `Label`.
    """

    custom_id: str = msgspec.field(default_factory=str)
    """Comes back with what people pick. 1 to 100 characters."""

    placeholder: str | None = None
    """What people read before they pick, up to 150 characters."""

    min_values: int = 1
    """How many they must pick, up to 25.

    0 only works together with `required=False`.
    """

    max_values: int = 1
    """How many they can pick, up to 25."""

    required: bool = True
    """Whether people must answer. Only forms look at it."""

    disabled: bool = False
    """Whether nobody can use it now. A form cannot have such a menu."""


class SelectOption(base.Model, frozen=True, kw_only=True, omit_defaults=True):
    """One line in a menu with your own texts."""

    label: str = msgspec.field(default_factory=str)
    """What people see, up to 100 characters."""

    value: str = msgspec.field(default_factory=str)
    """What the bot gets, up to 100 characters."""

    description: str | None = None
    """Smaller text below the label, up to 100 characters."""

    emoji: emojis.PartialEmoji | None = None
    default: bool = False
    """Whether it is picked from the start."""


class StringSelect(SelectMenu, frozen=True, kw_only=True, tag=3):
    """A menu with your own texts to pick from."""

    options: tuple[SelectOption, ...] = msgspec.field(
        default_factory=lambda: ()
    )
    """1 to 25."""


class SelectDefaultValueType(enums.OpenTextEnum):
    """What the ID in a menu belongs to."""

    USER = "user"
    ROLE = "role"
    CHANNEL = "channel"


class SelectDefaultValue(base.Model, frozen=True, kw_only=True):
    """A person, a role or a channel that is picked from the start."""

    id: snowflakes.Snowflake
    type: SelectDefaultValueType


class UserSelect(SelectMenu, frozen=True, kw_only=True, tag=5):
    """A menu to pick people. Discord fills it."""

    default_values: tuple[SelectDefaultValue, ...] = ()
    """How many there are must fit `min_values` and `max_values`."""


class RoleSelect(SelectMenu, frozen=True, kw_only=True, tag=6):
    """A menu to pick roles. Discord fills it."""

    default_values: tuple[SelectDefaultValue, ...] = ()
    """How many there are must fit `min_values` and `max_values`."""


class MentionableSelect(SelectMenu, frozen=True, kw_only=True, tag=7):
    """A menu to pick people and roles. Discord fills it."""

    default_values: tuple[SelectDefaultValue, ...] = ()
    """How many there are must fit `min_values` and `max_values`."""


class ChannelSelect(SelectMenu, frozen=True, kw_only=True, tag=8):
    """A menu to pick channels. Discord fills it."""

    channel_types: tuple[channels.ChannelType, ...] = ()
    """Which kinds of channels to show. Empty means all."""

    default_values: tuple[SelectDefaultValue, ...] = ()
    """How many there are must fit `min_values` and `max_values`."""


class MenuActionItemStyle(enums.OpenEnum):
    """How a line in an overflow menu looks, and what a click does."""

    DEFAULT = 1
    DANGER = 2
    """For what nobody can undo."""

    LINK = 3
    """Opens the `url` of the line. The bot does not hear of it."""


class MenuActionItem(
    components_lib.KnownComponent, frozen=True, kw_only=True, tag=26
):
    """One line in an overflow menu. It works like a button."""

    custom_id: str | None = None
    """Comes back with each click. 1 to 100 characters.

    Each line needs its own, except for links.
    """

    label: str = msgspec.field(default_factory=str)
    """1 to 80 characters."""

    style: MenuActionItemStyle = MenuActionItemStyle.DEFAULT
    description: str | None = None
    """Smaller text below the label, 1 to 100 characters."""

    url: str | None = None
    """Where a link goes, up to 512 characters."""

    emoji: emojis.PartialEmoji | None = None
    disabled: bool = False
    """Whether nobody can click it."""


class OverflowMenuGroup(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """Lines in an overflow menu that belong together."""

    label: str | None = None
    """A title above the lines, 1 to 80 characters."""

    components: tuple[components_lib.Component, ...] = msgspec.field(
        default_factory=lambda: ()
    )
    """Each one is a `MenuActionItem`."""


class OverflowMenu(
    components_lib.KnownComponent, frozen=True, kw_only=True, tag=25
):
    """A button that opens a list of actions.

    It stands in an `ActionRow` or beside a `Section`. Only layouts can
    have one.
    """

    groups: tuple[OverflowMenuGroup, ...] = msgspec.field(
        default_factory=lambda: ()
    )
    """1 to 8, with up to 8 lines in all groups together."""
