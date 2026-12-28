"""What can stand on a message, besides text, files and boxes."""

from collections.abc import Mapping
import datetime
from typing import override

import msgspec

from phobos.models.applications import applications
from phobos.models.applications import commands
from phobos.models.basics import base
from phobos.models.basics import connected
from phobos.models.basics import enums
from phobos.models.basics import links
from phobos.models.basics import mentions
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.channels import channels
from phobos.models.guilds import members
from phobos.models.users import users


class MentionedUser(users.User, frozen=True, kw_only=True):
    """Someone whom a message mentions."""

    member: members.Member | None = None
    """What the server knows about them. Only `MessageCreate` and
    `MessageUpdate` have it.
    """

    def __post_init__(self) -> None:
        """Tells the member who it is, because Discord does not."""
        super().__post_init__()
        if self.member is not None and self.member.user is None:
            # Not this object, because it would contain itself then.
            user = connected.copy_as(users.User, self)
            member = connected.replace(self.member, user=user)
            msgspec.structs.force_setattr(self, "member", member)


class ChannelMention(
    mentions.Mentionable, unique.Unique, frozen=True, kw_only=True
):
    """A channel that a published message mentions."""

    guild_id: snowflakes.Snowflake | None = None
    """The server of the channel, which is mostly another one."""

    type: channels.ChannelType = channels.ChannelType.GUILD_TEXT
    name: str = ""

    @property
    @override
    def mention(self) -> str:
        """Text that becomes a link to this channel in a message."""
        return f"<#{int(self.id)}>"


class MessageReferenceType(enums.OpenEnum):
    """How a message uses another one."""

    DEFAULT = 0
    """It points to it, such as a reply."""

    FORWARD = 1
    """It carries a copy of it."""


class MessageReference(base.Model, frozen=True, kw_only=True):
    """Where another message is.

    Not only replies have one. A forward, a published copy, a pin, a new
    thread and the end of a poll have one too.
    """

    type: MessageReferenceType = MessageReferenceType.DEFAULT
    message_id: snowflakes.Snowflake | None = None
    """None when it is about a channel, such as a new thread."""

    channel_id: snowflakes.Snowflake | None = None
    guild_id: snowflakes.Snowflake | None = None
    """None for a direct message."""

    fail_if_not_exists: bool = True
    """Only for sending. Messages from Discord do not say it."""

    @property
    def jump_url(self) -> str | None:
        """A link to the other message, if this is about a message."""
        if self.channel_id is None or self.message_id is None:
            return None
        return links.find_message(
            self.guild_id, self.channel_id, self.message_id
        )


class MessageActivityType(enums.OpenEnum):
    """What an invite to a game asks people to do."""

    JOIN = 1
    SPECTATE = 2
    LISTEN = 3
    JOIN_REQUEST = 5
    """The sender asks to come in."""

    STREAM_REQUEST = 6


class MessageActivity(base.Model, frozen=True, kw_only=True):
    """An invite to play or listen together."""

    type: MessageActivityType | None = None
    party_id: str | None = None
    """The group of players, as the game calls it in its activity."""


class MessageCall(base.Model, frozen=True, kw_only=True):
    """A call in a direct message or a group."""

    participants: tuple[snowflakes.Snowflake, ...] = ()
    """The people who took part."""

    ended_timestamp: datetime.datetime | None = None
    """None while the call goes on."""


class RoleSubscriptionData(base.Model, frozen=True, kw_only=True):
    """What someone pays for when they subscribe to a role."""

    role_subscription_listing_id: snowflakes.Snowflake | None = None
    """What is for sale. It is also the ID of the SKU."""

    tier_name: str = ""
    total_months_subscribed: int = 0
    """All months together, also with breaks between them."""

    is_renewal: bool = False
    """Whether they pay again, and not for the first time."""


class PurchaseType(enums.OpenEnum):
    """What kind of thing someone bought."""

    GUILD_PRODUCT = 0
    """Something from the shop of the server."""


class GuildProductPurchase(base.Model, frozen=True, kw_only=True):
    """What someone bought in the shop of a server."""

    listing_id: snowflakes.Snowflake | None = None
    product_name: str = ""


class PurchaseNotification(base.Model, frozen=True, kw_only=True):
    """Says that someone bought something."""

    type: PurchaseType | None = None
    guild_product_purchase: GuildProductPurchase | None = None


class BaseThemeType(enums.OpenEnum):
    """The look behind the colors of a theme."""

    UNSET = 0
    """The same as `DARK`."""

    DARK = 1
    LIGHT = 2
    DARKER = 3
    MIDNIGHT = 4


class SharedClientTheme(base.Model, frozen=True, kw_only=True):
    """Colors for the Discord app that someone shares."""

    colors: tuple[str, ...] = ()
    """Up to five, such as `5865F2`."""

    gradient_angle: int = 0
    """The direction of the colors, from 0 to 360 degrees."""

    base_mix: int = 0
    """How strong the colors are, from 0 to 100."""

    base_theme: BaseThemeType | None = None


class MessageLobbyMember(base.Model, frozen=True, kw_only=True):
    """What the lobby of a game knows about who wrote a message."""

    additional_name: str = ""
    """A second name, which the game chose."""


class MessageInteractionMetadata(unique.Unique, frozen=True, kw_only=True):
    """What someone did, so that an app sent this message.

    Each kind of interaction fills only some of the fields.
    """

    type: commands.InteractionType | None = None
    user: users.User | None = None
    """Who did it."""

    authorizing_integration_owners: Mapping[
        applications.ApplicationIntegrationType, snowflakes.Snowflake
    ] = {}
    """Who installed the app: `GUILD_INSTALL` leads to the server, or to
    0 in a direct message. `USER_INSTALL` leads to a person.
    """

    original_response_message_id: snowflakes.Snowflake | None = None
    """The first answer, if this message is a later one."""

    target_user: users.User | None = None
    """The person under a right click."""

    target_message_id: snowflakes.Snowflake | None = None
    """The message under a right click."""

    interacted_message_id: snowflakes.Snowflake | None = None
    """The message with the button or the menu."""

    triggering_interaction_metadata: "MessageInteractionMetadata | None" = None
    """What opened the form, if this is about a form."""


class MessageInteraction(unique.Unique, frozen=True, kw_only=True):
    """The command that a message answers.

    Old. `interaction_metadata` of the message says it better.
    """

    type: commands.InteractionType | None = None
    name: str = ""
    """The command, after the names of its groups."""

    name_localized: str | None = None
    user: users.User | None = None
    """Who used the command."""

    member: members.Member | None = None
    """The same person in the server, without `user`."""
