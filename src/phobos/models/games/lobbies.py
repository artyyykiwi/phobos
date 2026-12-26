"""Rooms where the players of a game meet, and what they write."""

from collections.abc import Mapping
import datetime
import enum

from phobos.models.applications import applications
from phobos.models.basics import base
from phobos.models.basics import links
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.channels import channels
from phobos.models.components import components as components_lib
from phobos.models.messages import attachments as attachments_lib
from phobos.models.messages import message_details
from phobos.models.messages import message_types
from phobos.models.users import users


class LobbyMemberFlags(enum.IntFlag):
    """What someone may do in a lobby."""

    CAN_LINK_LOBBY = 1 << 0
    """Connect the lobby with a channel of a server."""


class LobbyMember(base.Model, frozen=True, kw_only=True, omit_defaults=True):
    """Someone in a lobby."""

    id: snowflakes.Snowflake
    """The ID of the person."""

    metadata: Mapping[str, str] | None = None
    """Notes of the game about this person."""

    flags: LobbyMemberFlags = LobbyMemberFlags(0)
    additional_name: str | None = None
    """Another name, such as the one of their character."""


class Lobby(unique.Unique, frozen=True, kw_only=True):
    """A room for the players of a game."""

    application_id: snowflakes.Snowflake | None = None
    metadata: Mapping[str, str] | None = None
    """Notes of the game, with up to 1,000 characters together."""

    members: tuple[LobbyMember, ...] = ()
    linked_channel: channels.Channel | None = None
    """A channel in a server. It gets the messages of the lobby too."""

    flags: int = 0
    """Discord does not say what the bits mean."""

    override_event_webhooks_url: str | None = None
    """Discord does not explain it. By its name, it is the web server
    for events about this lobby, in place of the one of the app.
    """


class LobbyMessage(unique.Unique, frozen=True, kw_only=True):
    """A message in a lobby."""

    type: message_types.MessageType = message_types.MessageType.DEFAULT
    content: str = ""
    lobby_id: snowflakes.Snowflake | None = None
    channel_id: snowflakes.Snowflake | None = None
    """The same as `lobby_id`, or the linked channel."""

    author: users.User | None = None
    lobby_member: message_details.MessageLobbyMember | None = None
    """None if the author had no other name at that moment."""

    metadata: Mapping[str, str] | None = None
    """What the game sent along. Discord does not keep it."""

    moderation_metadata: Mapping[str, str] | None = None
    """What the app decided about the message, in its own words."""

    flags: message_types.MessageFlags = message_types.MessageFlags(0)
    application_id: snowflakes.Snowflake | None = None
    timestamp: datetime.datetime | None = None
    """When someone wrote it, but only if it was changed later.

    `id.created_at` always knows it.
    """

    edited_timestamp: datetime.datetime | None = None


class GameDirectMessage(unique.Unique, frozen=True, kw_only=True):
    """A DM between two people, of whom one or both are in a game.

    If one of them has an account on Discord, a whole `Message` comes.
    If not, only some of its fields come. This class fits both.
    """

    type: message_types.MessageType = message_types.MessageType.DEFAULT
    content: str = ""
    channel_id: snowflakes.Snowflake | None = None
    """The DM. People who are not friends have none, and then this is
    the ID of the other person.
    """

    lobby_id: snowflakes.Snowflake | None = None
    """Only for a message in a channel that is linked to a lobby."""

    channel: channels.Channel | None = None
    """The DM, with the people in it."""

    author: users.User | None = None
    recipient_id: snowflakes.Snowflake | None = None
    flags: message_types.MessageFlags = message_types.MessageFlags(0)
    application_id: snowflakes.Snowflake | None = None
    activity: message_details.MessageActivity | None = None
    """An invite to a game."""

    application: applications.Application | None = None
    """The game that `activity` is about."""

    timestamp: datetime.datetime | None = None
    attachments: tuple[attachments_lib.Attachment, ...] = ()
    components: tuple[components_lib.Component, ...] = ()


class LobbyInvite(base.Model, frozen=True, kw_only=True):
    """An invite to the channel that is linked to a lobby.

    It is for one person, works once, and only for an hour.
    """

    code: str = ""

    @property
    def url(self) -> str:
        """The link that the person opens."""
        return links.find_invite(self.code)
