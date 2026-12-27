"""Everything that travels through the voice gateway, both ways.

Most frames are JSON text, and here such a message is a `str`. Messages
for the end-to-end encryption are binary, so they are `bytes`.
"""

import enum
import struct
from typing import Annotated, ClassVar, Final, Self, override

import msgspec

from phobos import errors
from phobos import models

_BINARY_HEAD: Final = struct.Struct(">HB")
_KEY_BYTES: Final = 32


class Opcode(enum.IntEnum):
    """What a frame is for."""

    IDENTIFY = 0
    SELECT_PROTOCOL = 1
    READY = 2
    HEARTBEAT = 3
    SESSION_DESCRIPTION = 4
    SPEAKING = 5
    HEARTBEAT_ACK = 6
    HELLO = 8
    CLIENTS_CONNECT = 11
    CLIENT_DISCONNECT = 13
    PREPARE_TRANSITION = 21
    EXECUTE_TRANSITION = 22
    TRANSITION_READY = 23
    PREPARE_EPOCH = 24
    EXTERNAL_SENDER = 25
    KEY_PACKAGE = 26
    PROPOSALS = 27
    COMMIT_WELCOME = 28
    ANNOUNCE_COMMIT = 29
    WELCOME = 30
    INVALID_COMMIT_WELCOME = 31


class Frame(models.Model, frozen=True, kw_only=True):
    """What Discord sends."""

    opcode: int = msgspec.field(name="op")
    """A plain number, because Discord may add new ones."""

    payload: msgspec.Raw = msgspec.field(
        default=msgspec.Raw(b"null"), name="d"
    )
    """JSON or binary data. The opcode says which."""

    sequence: int | None = msgspec.field(default=None, name="seq")
    """The number of this frame, if it has one."""


class LineKey(models.Custom):
    """The key between the bot and the server. It never shows itself."""

    __slots__ = ("raw",)

    def __init__(self, raw: bytes) -> None:
        """Keeps the bytes."""
        self.raw = raw

    @override
    @classmethod
    def from_json(cls, value: object) -> Self:
        """Reads a list of 32 numbers."""
        try:
            raw = bytes(msgspec.convert(value, list[int]))
        except (msgspec.ValidationError, ValueError):
            raw = b""  # The original error would show a number.
        if len(raw) != _KEY_BYTES:
            raise ValueError("Expected a list of 32 bytes")
        return cls(raw)


class Hello(models.Model, frozen=True, kw_only=True):
    """The first thing that Discord says."""

    heartbeat_interval: Annotated[float, msgspec.Meta(gt=0)]
    """In milliseconds."""


class Ready(models.Model, frozen=True, kw_only=True):
    """Discord accepts the bot and says where the sound goes."""

    ssrc: Annotated[int, msgspec.Meta(ge=0, lt=2**32)]
    """The bot's number. Every packet of sound carries it."""

    ip: str
    port: Annotated[int, msgspec.Meta(ge=0, lt=2**16)]
    modes: tuple[str, ...]
    """The ways to encrypt the line to the server."""


class SessionDescription(models.Model, frozen=True, kw_only=True):
    """The line for sound is ready."""

    secret_key: LineKey
    dave_protocol_version: int = 0
    """The version of the end-to-end encryption. 0 means none."""


class SpeakerUpdate(models.Model, frozen=True, kw_only=True):
    """Somebody starts or stops speaking."""

    ssrc: int
    user_id: models.Snowflake | None = None


class ClientsConnect(models.Model, frozen=True, kw_only=True):
    """People who are in the call."""

    user_ids: tuple[models.Snowflake, ...]


class ClientDisconnect(models.Model, frozen=True, kw_only=True):
    """Somebody left the call."""

    user_id: models.Snowflake


class PrepareTransition(models.Model, frozen=True, kw_only=True):
    """The encryption will change its version."""

    transition_id: int
    protocol_version: int


class ExecuteTransition(models.Model, frozen=True, kw_only=True):
    """Everyone is ready for the change, so it happens now."""

    transition_id: int


class PrepareEpoch(models.Model, frozen=True, kw_only=True):
    """The encryption will change its version, or start over."""

    epoch: int
    """1 means that everyone starts over with a new group."""

    protocol_version: int
    transition_id: int | None = None
    """The number of the step. A new group does not need it."""


class Command(models.Model, frozen=True, kw_only=True):
    """What the bot sends. Each class knows its own number."""

    opcode: ClassVar[Opcode]


class Identify(Command, frozen=True, kw_only=True):
    """Joins the call."""

    opcode: ClassVar[Opcode] = Opcode.IDENTIFY

    server_id: models.Snowflake
    user_id: models.Snowflake
    session_id: str
    token: models.Secret
    max_dave_protocol_version: int
    """The newest version of the end-to-end encryption we speak."""


class Address(models.Model, frozen=True, kw_only=True):
    """Where Discord should send the sound, and how."""

    address: str
    port: int
    mode: str


class SelectProtocol(Command, frozen=True, kw_only=True):
    """Chooses how the sound travels. Discord allows it only once."""

    opcode: ClassVar[Opcode] = Opcode.SELECT_PROTOCOL

    data: Address
    protocol: str = "udp"


class Heartbeat(Command, frozen=True, kw_only=True):
    """Shows that the bot is still there."""

    opcode: ClassVar[Opcode] = Opcode.HEARTBEAT

    nonce: int = msgspec.field(name="t")
    """Any number. Discord repeats it in the answer."""

    sequence: int = msgspec.field(name="seq_ack")
    """The number of the last frame that arrived, or -1."""


class Speaking(Command, frozen=True, kw_only=True):
    """Says that sound follows, or that it is over."""

    opcode: ClassVar[Opcode] = Opcode.SPEAKING

    speaking: int
    ssrc: int
    delay: int = 0


class TransitionReady(Command, frozen=True, kw_only=True):
    """Answers that the bot can use the new keys."""

    opcode: ClassVar[Opcode] = Opcode.TRANSITION_READY

    transition_id: int


class InvalidCommitWelcome(Command, frozen=True, kw_only=True):
    """Says that a step of the group was unreadable. It is repeated."""

    opcode: ClassVar[Opcode] = Opcode.INVALID_COMMIT_WELCOME

    transition_id: int


class BinaryCommand(Command, frozen=True, kw_only=True):
    """What the bot sends without JSON."""

    data: bytes


class KeyPackage(BinaryCommand, frozen=True, kw_only=True):
    """Lets the others invite the bot into their group."""

    opcode: ClassVar[Opcode] = Opcode.KEY_PACKAGE


class CommitWelcome(BinaryCommand, frozen=True, kw_only=True):
    """Changes the group, and welcomes everyone who is new."""

    opcode: ClassVar[Opcode] = Opcode.COMMIT_WELCOME


def decode(message: str | bytes) -> Frame:
    """Reads the frame around a payload.

    Raises:
        errors.DecodeError: This is not a frame.
    """
    if isinstance(message, str):
        return models.decode(message.encode(), Frame)
    if len(message) < _BINARY_HEAD.size:
        raise errors.DecodeError("This is not a valid Frame: it is too short")
    sequence, opcode = _BINARY_HEAD.unpack_from(message)
    payload = msgspec.Raw(message[_BINARY_HEAD.size :])
    return Frame(opcode=opcode, payload=payload, sequence=sequence)


def encode(command: Command) -> str | bytes:
    """Puts a command into its frame."""
    if isinstance(command, BinaryCommand):
        return command.opcode.to_bytes(1) + command.data
    return models.encode({"op": command.opcode, "d": command}).decode()
