"""Who is online, and what they do."""

import datetime
import enum
from typing import Final

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import images
from phobos.models.basics import secrets as secrets_lib
from phobos.models.basics import snowflakes
from phobos.models.expressions import emojis
from phobos.models.users import users

# Where Discord keeps copies of pictures from other websites.
_PROXY = "https://media.discordapp.net"

_EPOCH: Final = datetime.datetime(1970, 1, 1, tzinfo=datetime.UTC)


class Status(enums.OpenTextEnum):
    """The colored dot beside someone's picture."""

    ONLINE = "online"
    DND = "dnd"
    """Do not disturb."""

    IDLE = "idle"
    """Away from the computer."""

    INVISIBLE = "invisible"
    """Online, but to others it looks like `OFFLINE`."""

    OFFLINE = "offline"


class ActivityType(enums.OpenEnum):
    """The word in front of an activity."""

    PLAYING = 0
    STREAMING = 1
    """Live on Twitch or YouTube, with a link in `url`."""

    LISTENING = 2
    WATCHING = 3
    CUSTOM = 4
    """A text of their own in `state`, with an `emoji`.

    People can hide it from all servers, or only from those with more
    than 200 members.
    """

    COMPETING = 5


class StatusDisplayType(enums.OpenEnum):
    """Which text of an activity stands in the list of members."""

    NAME = 0
    STATE = 1
    DETAILS = 2


class ActivityFlags(enum.IntFlag):
    """What an activity offers to others."""

    INSTANCE = 1 << 0
    JOIN = 1 << 1
    SPECTATE = 1 << 2
    JOIN_REQUEST = 1 << 3
    SYNC = 1 << 4
    PLAY = 1 << 5
    PARTY_PRIVACY_FRIENDS = 1 << 6
    PARTY_PRIVACY_VOICE_CHANNEL = 1 << 7
    EMBEDDED = 1 << 8


class ActivityTimestamps(base.Model, frozen=True, kw_only=True):
    """When an activity began, and when it ends.

    A game can write any number here. `started_at` and `ends_at` turn
    them into dates.
    """

    start: int | None = None
    """In milliseconds since 1970."""

    end: int | None = None
    """In milliseconds since 1970."""

    @property
    def started_at(self) -> datetime.datetime | None:
        """When it began. None also if `start` cannot be a date."""
        return _read_time(self.start)

    @property
    def ends_at(self) -> datetime.datetime | None:
        """When it ends. None also if `end` cannot be a date."""
        return _read_time(self.end)


class ActivityParty(base.Model, frozen=True, kw_only=True):
    """The group that someone plays with."""

    id: str | None = None
    """Any text. The game chooses it."""

    size: tuple[int, int] | None = None
    """How many are in it now, and how many fit in."""


class ActivityAssets(base.Model, frozen=True, kw_only=True):
    """The pictures of an activity, and the texts on them.

    Any app can write anything here, so do not trust it. A picture is an
    ID or another short text. `Activity.large_image_url` and
    `Activity.small_image_url` make addresses of them.
    """

    large_image: str | None = None
    large_text: str | None = None
    """What people see when the mouse is on the picture."""

    large_url: str | None = None
    """What opens when they click on the picture."""

    small_image: str | None = None
    small_text: str | None = None
    """What people see when the mouse is on the picture."""

    small_url: str | None = None
    """What opens when they click on the picture."""

    invite_cover_image: str | None = None
    """The wide picture on an invite to the game."""


class ActivitySecrets(base.Model, frozen=True, kw_only=True):
    """What other people's games need to come in."""

    join: secrets_lib.Secret | None = None
    """To join the party."""

    spectate: secrets_lib.Secret | None = None
    """To watch the game."""

    match: secrets_lib.Secret | None = None
    """To find this one match."""


class Activity(base.Model, frozen=True, kw_only=True):
    """What someone does, such as playing a game.

    A bot can choose only `name`, `state`, `type` and `url` for itself.
    """

    name: str = ""
    type: ActivityType = ActivityType.PLAYING
    url: str | None = None
    """Where to watch a stream. Only Twitch and YouTube work."""

    created_at: int | None = None
    """When Discord heard of it. This is not a date, but a number of
    milliseconds since 1970.
    """

    timestamps: ActivityTimestamps | None = None
    application_id: snowflakes.Snowflake | None = None
    """The game or the app."""

    status_display_type: StatusDisplayType | None = None
    details: str | None = None
    """The first line below the name, such as the kind of match."""

    details_url: str | None = None
    """What opens when people click on `details`."""

    state: str | None = None
    """The second line, or the text of a custom status."""

    state_url: str | None = None
    """What opens when people click on `state`."""

    emoji: emojis.PartialEmoji | None = None
    """Only a custom status has one."""

    party: ActivityParty | None = None
    assets: ActivityAssets | None = None
    secrets: ActivitySecrets | None = None
    instance: bool = False
    """Whether it is one match, with a beginning and an end."""

    flags: ActivityFlags = ActivityFlags(0)
    buttons: tuple[str, ...] = ()
    """The texts on up to 2 buttons, without their addresses."""

    @property
    def large_image_url(self) -> str | None:
        """The large picture.

        None if there is none, and for a kind of picture that Discord
        does not explain.
        """
        assets = self.assets or ActivityAssets()
        return self._find_image(assets.large_image)

    @property
    def small_image_url(self) -> str | None:
        """The small picture. None as in `large_image_url`."""
        assets = self.assets or ActivityAssets()
        return self._find_image(assets.small_image)

    def _find_image(self, name: str | None) -> str | None:
        """Reads the two forms that Discord's documentation knows."""
        if name is None:
            return None
        if name.startswith("mp:"):
            return f"{_PROXY}/{name.removeprefix('mp:')}"
        if name.isdecimal() and self.application_id is not None:
            folder = f"app-assets/{int(self.application_id)}"
            return images.find_image(folder, name)
        return None


class ClientStatus(base.Model, frozen=True, kw_only=True):
    """Where someone is online. None means that they are not there."""

    desktop: Status | None = None
    mobile: Status | None = None
    web: Status | None = None
    """In a browser. Bots are here too."""

    vr: Status | None = None
    """With a headset for virtual reality."""


class Presence(base.Model, frozen=True, kw_only=True):
    """Whether someone is online, and what they do.

    It needs the intent `GUILD_PRESENCES`. Without it, only
    `GuildCreate` has a few: of the bot, and of people in voice
    channels.
    """

    user: users.User
    """Often only the ID is real. Then the names are empty, and
    `avatar_url` is a default picture, not the one of this person.
    """

    guild_id: snowflakes.Snowflake | None = None
    """None in the list that comes with a server."""

    status: Status | None = None
    activities: tuple[Activity, ...] = ()
    client_status: ClientStatus = ClientStatus()


def _read_time(milliseconds: int | None) -> datetime.datetime | None:
    """Turns a number from a game into a date, if it can be one."""
    if milliseconds is None:
        return None
    try:
        return _EPOCH + datetime.timedelta(milliseconds=milliseconds)
    except OverflowError:
        return None
