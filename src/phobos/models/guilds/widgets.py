"""The widget: a small view of a server for other websites."""

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.users import presences


class GuildWidgetStyle(enums.OpenTextEnum):
    """How the widget looks as a picture."""

    SHIELD = "shield"
    """A small badge with the number of people who are online."""

    BANNER1 = "banner1"
    """Large, with "Powered by Discord" at the bottom."""

    BANNER2 = "banner2"
    """Small, with Discord's logo on the right."""

    BANNER3 = "banner3"
    """Large, with Discord's logo and "Chat now" at the bottom."""

    BANNER4 = "banner4"
    """With Discord's logo at the top, and a button to join below."""


class GuildWidgetSettings(base.Model, frozen=True, kw_only=True):
    """Whether a server has a widget, and where it leads."""

    enabled: bool = False
    channel_id: snowflakes.Snowflake | None = None
    """The channel of the invite. None means that there is no invite."""


class GuildWidgetChannel(unique.Unique, frozen=True, kw_only=True):
    """A voice or stage channel that is open for everyone."""

    name: str = ""
    position: int = 0


class GuildWidgetMember(base.Model, frozen=True, kw_only=True):
    """Someone who is online, without telling who it really is."""

    id: str
    """Not a real ID, because Discord hides who it is."""

    username: str = ""
    discriminator: str = "0000"
    """Always the same, because Discord hides the real one."""

    avatar: str | None = None
    """Always None. The picture is only in `avatar_url`."""

    avatar_url: str = ""
    status: presences.Status | None = None

    activity: presences.Activity | None = None
    """What the person does. Only the name of it is known."""

    channel_id: snowflakes.Snowflake | None = None
    """The voice channel that the person is in. The fields below are
    only filled then.
    """

    deaf: bool = False
    """Whether a moderator took away their sound."""

    mute: bool = False
    """Whether a moderator muted them."""

    self_deaf: bool = False
    self_mute: bool = False
    suppress: bool = False
    """Whether they only listen, as on a stage."""


class GuildWidget(base.Model, frozen=True, kw_only=True):
    """What the widget of a server shows. Everyone can read it."""

    id: snowflakes.Snowflake
    """The ID of the server."""

    name: str = ""
    instant_invite: str | None = None
    """A link that lets people join."""

    channels: tuple[GuildWidgetChannel, ...] = ()
    members: tuple[GuildWidgetMember, ...] = ()
    """At most 100 of the people who are online."""

    presence_count: int | None = None
    """How many people are online."""
