"""Groups of people with the same rights."""

import enum
from typing import override

import msgspec

from phobos import permissions as permissions_lib
from phobos.models.basics import base
from phobos.models.basics import images
from phobos.models.basics import mentions
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.guilds import role_actions


class RoleFlags(enum.IntFlag):
    """What else is special about a role."""

    IN_PROMPT = 1 << 0
    """New members can pick it when they answer questions."""


class RoleColors(base.Model, frozen=True, kw_only=True):
    """The colors of the names of people with a role.

    A color is a number such as `0xFF0000` for red. Only servers with
    the feature `ENHANCED_ROLE_COLORS` can use more than one.
    """

    primary_color: int = 0
    """0 is no color. Then the next role of a person decides."""

    secondary_color: int | None = None
    """The name goes from the first color to this one."""

    tertiary_color: int | None = None
    """Only for the holographic look, which has three fixed colors."""


class RoleTags(base.Model, frozen=True, kw_only=True):
    """Why a role exists, if no person made it."""

    bot_id: snowflakes.Snowflake | None = None
    """Set for the role that a bot brought with it."""

    integration_id: snowflakes.Snowflake | None = None
    """The bot or the service that looks after the role."""

    subscription_listing_id: snowflakes.Snowflake | None = None
    """The SKU that people subscribe to when they buy the role."""

    # Discord sends null for yes, and nothing for no. As plain fields,
    # both would look like no.
    _premium_subscriber: msgspec.UnsetType | None = msgspec.field(
        default=msgspec.UNSET, name="premium_subscriber"
    )
    _available_for_purchase: msgspec.UnsetType | None = msgspec.field(
        default=msgspec.UNSET, name="available_for_purchase"
    )
    _guild_connections: msgspec.UnsetType | None = msgspec.field(
        default=msgspec.UNSET, name="guild_connections"
    )

    @property
    def premium_subscriber(self) -> bool:
        """Whether this is the role of the people who boost."""
        return self._premium_subscriber is None

    @property
    def available_for_purchase(self) -> bool:
        """Whether people can buy the role."""
        return self._available_for_purchase is None

    @property
    def guild_connections(self) -> bool:
        """Whether people get the role for a linked account."""
        return self._guild_connections is None


class Role(
    role_actions.RoleActions,
    mentions.Mentionable,
    unique.Unique,
    frozen=True,
    kw_only=True,
):
    """A group of people with the same rights.

    It is equal to its own ID, so `role in member.roles` works.
    """

    id: snowflakes.Snowflake
    """The role `@everyone` has the ID of the server."""

    name: str = ""
    permissions: permissions_lib.Permissions = permissions_lib.Permissions(0)
    """Also empty when Discord does not say, such as in an invite."""

    position: int = 0
    """`@everyone` has 0. Roles with the same number go by their IDs."""

    color: int = 0
    """The same as `colors.primary_color`. 0 is no color."""

    colors: RoleColors | None = None
    """All colors. None is possible only in the template of a server."""

    hoist: bool = False
    """Whether its members have their own group in the list."""

    icon: str | None = None
    """The name of the picture. `icon_url` is the whole address."""

    unicode_emoji: str | None = None
    """A normal emoji in the place of a picture."""

    managed: bool = False
    """Whether a bot or a service owns it. People cannot give it."""

    mentionable: bool = False
    """Whether everyone may mention it."""

    tags: RoleTags = RoleTags()
    flags: RoleFlags = RoleFlags(0)

    @override
    def __eq__(self, other: object) -> bool:
        if isinstance(other, int):
            return self.id == other
        return super().__eq__(other)

    @override
    def __hash__(self) -> int:
        return super().__hash__()

    @property
    @override
    def mention(self) -> str:
        """Text that becomes a link to this role in a message."""
        return f"<@&{int(self.id)}>"

    @property
    def icon_url(self) -> str | None:
        """The small picture beside the names of its members."""
        if self.icon is None:
            return None
        return images.find_image(f"role-icons/{int(self.id)}", self.icon)
