"""Everything that travels through the gateway, in both directions.

Each payload comes in a frame, with an opcode that says what it is for.
Discord's own names for the fields have one letter, so they stay here.
"""

import enum
import sys
from typing import Annotated, ClassVar, Final

import msgspec

from phobos import errors
from phobos import intents as intents_lib
from phobos import models

MOST_BYTES: Final = 4096
"""Discord closes the connection when a frame is larger."""


class Opcode(enum.IntEnum):
    """What a frame is for."""

    DISPATCH = 0
    HEARTBEAT = 1
    IDENTIFY = 2
    UPDATE_PRESENCE = 3
    UPDATE_VOICE_STATE = 4
    RESUME = 6
    RECONNECT = 7
    REQUEST_GUILD_MEMBERS = 8
    INVALID_SESSION = 9
    HELLO = 10
    HEARTBEAT_ACK = 11
    REQUEST_SOUNDBOARD_SOUNDS = 31
    REQUEST_CHANNEL_INFO = 43


class Frame(models.Model, frozen=True, kw_only=True):
    """What Discord sends."""

    opcode: int = msgspec.field(name="op")
    """A plain number, because Discord may add new ones."""

    payload: msgspec.Raw = msgspec.field(
        default=msgspec.Raw(b"null"), name="d"
    )
    """It stays raw until the opcode and the name say what it is."""

    sequence: int | None = msgspec.field(default=None, name="s")
    """The number of an event."""

    name: str | None = msgspec.field(default=None, name="t")
    """Which event it is, such as `MESSAGE_CREATE`."""


class Hello(models.Model, frozen=True, kw_only=True):
    """The first thing that Discord says."""

    heartbeat_interval: Annotated[int, msgspec.Meta(gt=0)]
    """In milliseconds."""


class Command(models.Model, frozen=True, kw_only=True, omit_defaults=True):
    """What the client sends. Each class knows its own number.

    A field that is left out has a default. So a field that must arrive
    as `null` has none.
    """

    opcode: ClassVar[Opcode]


class Properties(models.Model, frozen=True, kw_only=True):
    """Which library this is."""

    os: str = sys.platform
    browser: str = "phobos"
    device: str = "phobos"


class ShownActivity(
    models.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """The only fields of an activity that a bot can choose."""

    name: str
    type: models.ActivityType
    state: str | None = None
    url: str | None = None


class UpdatePresence(Command, frozen=True, kw_only=True):
    """Changes what people see of the bot."""

    opcode: ClassVar[Opcode] = Opcode.UPDATE_PRESENCE

    since: int | None
    """When the bot went idle, in milliseconds since 1970."""

    activities: tuple[ShownActivity, ...]
    status: models.Status
    afk: bool


class Identify(Command, frozen=True, kw_only=True):
    """Starts a new session. Discord allows 1,000 of them a day."""

    opcode: ClassVar[Opcode] = Opcode.IDENTIFY

    token: models.Secret
    intents: intents_lib.Intents
    properties: Properties
    shard: tuple[int, int] | None = None
    """The number of this connection, and how many there are."""

    presence: UpdatePresence | None = None


class Resume(Command, frozen=True, kw_only=True):
    """Continues a session and asks for the missed events."""

    opcode: ClassVar[Opcode] = Opcode.RESUME

    token: models.Secret
    session_id: str
    sequence: int | None = msgspec.field(name="seq")
    """The number of the last event that arrived."""


class UpdateVoiceState(Command, frozen=True, kw_only=True):
    """Joins a voice channel, moves to another one or leaves."""

    opcode: ClassVar[Opcode] = Opcode.UPDATE_VOICE_STATE

    guild_id: models.Snowflake
    channel_id: models.Snowflake | None
    """`None` leaves."""

    self_mute: bool
    self_deaf: bool


class RequestGuildMembers(Command, frozen=True, kw_only=True):
    """Asks for people, by the start of their names or by their IDs."""

    opcode: ClassVar[Opcode] = Opcode.REQUEST_GUILD_MEMBERS

    guild_id: models.Snowflake
    query: str | None = None
    """Empty text means everyone."""

    limit: int | None = None
    """It belongs to `query`. 0 means everyone."""

    user_ids: tuple[models.Snowflake, ...] | None = None
    presences: bool = False
    nonce: str | None = None
    """Discord repeats this text in the answer."""


class RequestSoundboardSounds(Command, frozen=True, kw_only=True):
    """Asks for the sounds of some servers."""

    opcode: ClassVar[Opcode] = Opcode.REQUEST_SOUNDBOARD_SOUNDS

    guild_ids: tuple[models.Snowflake, ...]


class RequestChannelInfo(Command, frozen=True, kw_only=True):
    """Asks what the voice channels of a server show."""

    opcode: ClassVar[Opcode] = Opcode.REQUEST_CHANNEL_INFO

    guild_id: models.Snowflake
    fields: tuple[str, ...]


def encode(command: Command) -> bytes:
    """Puts a command into its frame.

    Raises:
        errors.PayloadTooLargeError: Discord would refuse the size.
    """
    raw = models.encode({"op": command.opcode, "d": command})
    if len(raw) > MOST_BYTES:
        raise errors.PayloadTooLargeError(
            f"{type(command).__name__} has {len(raw)} bytes, but the gateway "
            f"allows only {MOST_BYTES}. Send less at once."
        )
    return raw


def encode_heartbeat(sequence: int | None) -> bytes:
    """Makes the one frame whose payload is only a number."""
    return models.encode({"op": Opcode.HEARTBEAT, "d": sequence})
