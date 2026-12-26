"""Messages."""

from collections.abc import Mapping
import datetime

import msgspec

from phobos.models.applications import applications
from phobos.models.basics import base
from phobos.models.basics import connected
from phobos.models.basics import links
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.channels import channels as channels_lib
from phobos.models.components import components as components_lib
from phobos.models.expressions import stickers as stickers_lib
from phobos.models.guilds import members as members_lib
from phobos.models.guilds import roles as roles_lib
from phobos.models.messages import attachments as attachments_lib
from phobos.models.messages import embeds as embeds_lib
from phobos.models.messages import message_actions
from phobos.models.messages import message_details
from phobos.models.messages import message_types
from phobos.models.messages import polls
from phobos.models.messages import reactions as reactions_lib
from phobos.models.users import users as users_lib


class ForwardedMessage(base.Model, frozen=True, kw_only=True):
    """A message as it was when someone forwarded it.

    Discord does not tell who wrote it. Each field means the same as in
    a `Message`.
    """

    type: message_types.MessageType = message_types.MessageType.DEFAULT
    content: str = ""
    timestamp: datetime.datetime | None = None
    edited_timestamp: datetime.datetime | None = None
    flags: message_types.MessageFlags = message_types.MessageFlags(0)
    mentions: tuple[users_lib.User, ...] = ()
    mention_roles: tuple[snowflakes.Snowflake, ...] = ()
    attachments: tuple[attachments_lib.Attachment, ...] = ()
    embeds: tuple[embeds_lib.Embed, ...] = ()
    components: tuple[components_lib.Component, ...] = ()
    sticker_items: tuple[stickers_lib.StickerItem, ...] = ()
    stickers: tuple[stickers_lib.Sticker, ...] = ()

    def __post_init__(self) -> None:
        """Says that the stickers can be from any server."""
        connected.move(self.stickers, None)


class MessageSnapshot(base.Model, frozen=True, kw_only=True):
    """A copy of a message, from the moment when someone forwarded it.

    It never changes, even if the original does.
    """

    message: ForwardedMessage = ForwardedMessage()


class Message(
    message_actions.MessageActions, unique.Unique, frozen=True, kw_only=True
):
    """A message in a channel."""

    channel_id: snowflakes.Snowflake
    author: users_lib.User
    """No person if a webhook sent it. Then this has only the ID, the
    name and the picture of the webhook.
    """

    type: message_types.MessageType = message_types.MessageType.DEFAULT
    content: str = ""
    """Empty without the Message Content intent. So are `embeds`,
    `attachments`, `components` and `poll`.

    The bot always sees its own messages, direct messages with it, those
    that mention it, and one that someone right-clicks for a command.
    """

    timestamp: datetime.datetime | None = None
    """When someone wrote it. `id.created_at` knows it too, and is never
    None.
    """

    edited_timestamp: datetime.datetime | None = None
    """None if nobody changed it."""

    flags: message_types.MessageFlags = message_types.MessageFlags(0)
    mentions: tuple[message_details.MentionedUser, ...] = ()
    """`user in message.mentions` looks for someone."""

    mention_roles: tuple[snowflakes.Snowflake, ...] = ()
    attachments: tuple[attachments_lib.Attachment, ...] = ()
    """Files. One that an embed or a component shows is not here."""

    embeds: tuple[embeds_lib.Embed, ...] = ()
    components: tuple[components_lib.Component, ...] = ()
    """Buttons, menus and the parts of a layout."""

    sticker_items: tuple[stickers_lib.StickerItem, ...] = ()
    stickers: tuple[stickers_lib.Sticker, ...] = ()
    """Old. Use `sticker_items`."""

    guild_id: snowflakes.Snowflake | None = None
    """The server. Only `MessageCreate` and `MessageUpdate` have it.

    There, None means a direct message, or an answer that only one
    person sees. Everywhere else None says nothing: after a REST call,
    in an interaction, and in `referenced_message`.
    """

    member: members_lib.Member | None = None
    """What the server knows about the author.

    Only `MessageCreate` and `MessageUpdate` have it, and not for
    webhooks.
    """

    channel_type: channels_lib.ChannelType | None = None
    """Only `MessageCreate` and `MessageUpdate` have it."""

    tts: bool = False
    """Whether Discord read it out loud. False after an edit."""

    mention_everyone: bool = False
    """Whether it pings `@everyone` or `@here`. The words can also stand
    in the text without a ping.
    """

    mention_channels: tuple[message_details.ChannelMention, ...] = ()
    """Only a copy from an announcement channel has them, and only
    channels that everyone can see.
    """

    reactions: tuple[reactions_lib.Reaction, ...] = ()
    nonce: int | str | None = None
    """What the sender chose, to know its own message again."""

    pinned: bool = False
    webhook_id: snowflakes.Snowflake | None = None
    """Answers of an app come through a webhook too. Their `author` is
    the bot.
    """

    activity: message_details.MessageActivity | None = None
    application: applications.Application | None = None
    """The game that `activity` is about."""

    application_id: snowflakes.Snowflake | None = None
    """The app, if this answers a command, a button or a form, or if a
    webhook of an app sent it.
    """

    message_reference: message_details.MessageReference | None = None
    """Where another message is. See `is_reply` and `is_forward`."""

    message_snapshots: tuple[MessageSnapshot, ...] = ()
    """What was forwarded. Discord allows one today."""

    # Discord tells three things apart: a message, null for one that is
    # gone, and nothing. People see them as two easy properties.
    _referenced_message: "Message | msgspec.UnsetType | None" = msgspec.field(
        default=msgspec.UNSET, name="referenced_message"
    )

    interaction_metadata: message_details.MessageInteractionMetadata | None = (
        None
    )
    """What someone did, if this is the answer of an app."""

    interaction: message_details.MessageInteraction | None = None
    """Old. Use `interaction_metadata`."""

    thread: channels_lib.Channel | None = None
    """The thread that started from this message."""

    position: int | None = None
    """About where it is in its thread. The numbers grow, but some are
    left out and some come twice. To sort messages, use their `id`.
    """

    role_subscription_data: message_details.RoleSubscriptionData | None = None
    purchase_notification: message_details.PurchaseNotification | None = None
    resolved: "Resolved | None" = None
    """The objects behind the IDs in this message."""

    poll: polls.Poll | None = None
    """None also without the Message Content intent."""

    call: message_details.MessageCall | None = None
    shared_client_theme: message_details.SharedClientTheme | None = None
    lobby_member: message_details.MessageLobbyMember | None = None
    """Only for messages from the lobby of a game."""

    actor: users_lib.User | None = None
    """Who caused it, if that is not the author, such as the person who
    added a bot.
    """

    def __post_init__(self) -> None:
        """Tells its parts what Discord does not tell them."""
        super().__post_init__()
        if self.member is not None and self.member.user is None:
            member = connected.replace(self.member, user=self.author)
            msgspec.structs.force_setattr(self, "member", member)
        reference = self.message_reference
        source = reference.guild_id if reference else None
        connected.move(self.stickers, None)  # They can be from anywhere.
        if self.flags & message_types.MessageFlags.IS_CROSSPOST:
            connected.move((self.interaction, self.resolved), source)
        if source is not None and source != self.guild_id:
            connected.move(self.referenced_message, source)

    @property
    def referenced_message(self) -> "Message | None":
        """The message that this one is about.

        It is what a reply answers, what a thread started from, or what
        someone right-clicked for a command.

        None has three reasons: there is no such message, it is gone, or
        Discord did not look. See `is_reference_gone`.
        """
        return self._referenced_message or None

    @property
    def is_reference_gone(self) -> bool:
        """Whether someone deleted the message that this one is about.

        The first message of a thread also says so when the bot may not
        see the original.
        """
        return self._referenced_message is None

    @property
    def is_reply(self) -> bool:
        """Whether it is a reply to another message.

        Many other messages have a `message_reference` too.
        """
        return self.type == message_types.MessageType.REPLY

    @property
    def is_forward(self) -> bool:
        """Whether it only passes on another message.

        `content` is empty then. The text is in `message_snapshots`.
        """
        return (
            self.message_reference is not None
            and self.message_reference.type
            == message_details.MessageReferenceType.FORWARD
        )

    @property
    def is_voice_message(self) -> bool:
        """Whether someone spoke it.

        The sound is the only file in `attachments`.
        """
        return bool(self.flags & message_types.MessageFlags.IS_VOICE_MESSAGE)

    @property
    def is_private(self) -> bool:
        """Whether only the person who used the app can see it.

        Discord calls this ephemeral. A direct message is not private in
        this sense.
        """
        return bool(self.flags & message_types.MessageFlags.EPHEMERAL)

    @property
    def jump_url(self) -> str | None:
        """A link to this message, if Discord said where it is.

        Only `MessageCreate` and `MessageUpdate` say it. For any other
        message, use `find_jump_url`.
        """
        if self.guild_id is None and self.channel_type not in (
            channels_lib.ChannelType.DM,
            channels_lib.ChannelType.GROUP_DM,
        ):
            return None
        return self.find_jump_url(self.guild_id)

    def find_jump_url(self, guild_id: int | None) -> str:
        """Returns a link to this message.

        Args:
            guild_id: The server. None means a direct message.
        """
        return links.find_message(guild_id, self.channel_id, self.id)


class Resolved(base.Model, frozen=True, kw_only=True):
    """The objects behind the IDs that someone picked."""

    users: Mapping[snowflakes.Snowflake, users_lib.User] = {}
    members: Mapping[snowflakes.Snowflake, members_lib.Member] = {}
    """Those of the `users` who are in the server."""

    roles: Mapping[snowflakes.Snowflake, roles_lib.Role] = {}
    channels: Mapping[snowflakes.Snowflake, channels_lib.Channel] = {}
    messages: Mapping[snowflakes.Snowflake, Message] = {}
    attachments: Mapping[snowflakes.Snowflake, attachments_lib.Attachment] = {}

    def __post_init__(self) -> None:
        """Tells the members who they are, because Discord does not."""
        if self.members:
            members = {
                key: connected.replace(
                    member, user=member.user or self.users.get(key)
                )
                for key, member in self.members.items()
            }
            msgspec.structs.force_setattr(self, "members", members)
