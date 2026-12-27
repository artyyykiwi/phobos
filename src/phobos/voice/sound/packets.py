"""Packs sound into packets, and unpacks it (RTP, RFC 3550)."""

import struct
from typing import Final, NamedTuple

import msgspec

from phobos import models
from phobos.voice.encryption import ciphers

SILENCE: Final = b"\xf8\xff\xfe"
"""A frame that ends a sound without a click."""

SECONDS: Final = 0.02
"""How long each frame lasts."""

_SAMPLES: Final = 960  # At 48,000 samples a second, they last 20 ms.
_HEADER: Final = struct.Struct(">BBHII")
_VERSION: Final = 0x80
_OPUS: Final = 0x78


class Packet(msgspec.Struct, frozen=True, kw_only=True):
    """20 ms of sound from one person.

    Packets come in the order in which they arrive. Some get lost on the
    way, and some are late. The two counters show it. Each person has
    counters of their own. They can start with any number, and they
    start over when the person leaves and comes back.
    """

    user_id: models.Snowflake
    opus: bytes
    """The sound as Opus, with 48,000 samples a second."""

    number: int = 0
    """Counts the packets of this person. After 65,535 comes 0."""

    moment: int = 0
    """Counts the samples before this sound, 960 for each 20 ms. Some
    apps count their pauses too. After 4,294,967,295 comes 0."""


class Received(NamedTuple):
    """A sound that is still end-to-end encrypted."""

    ssrc: int
    """The number of the one who speaks."""

    number: int
    moment: int
    sound: bytes


class Packer:
    """Writes the header of each packet and encrypts the rest."""

    def __init__(self, ssrc: int, cipher: ciphers.Cipher) -> None:
        """Starts with packet 0.

        Args:
            ssrc: The bot's own number.
            cipher: Encrypts the line to the server.
        """
        self._ssrc = ssrc
        self._cipher = cipher
        self._count = 0

    def pack(self, sound: bytes) -> bytes:
        """Makes the next packet."""
        header = _HEADER.pack(
            _VERSION,
            _OPUS,
            self._count % 2**16,
            self._count * _SAMPLES % 2**32,
            self._ssrc,
        )
        self._count += 1
        return header + self._cipher.encrypt(header, sound)

    def unpack(self, raw: bytes) -> Received | None:
        """Reads a packet from Discord. Anything but sound is `None`."""
        if len(raw) < _HEADER.size:
            return None
        flags, kind, number, moment, ssrc = _HEADER.unpack_from(raw)
        if flags & 0xC0 != _VERSION or kind & 0x7F != _OPUS:
            return None
        has_padding, has_extension = flags & 0x20, flags & 0x10
        # The numbers of mixed speakers belong to the header, and so do
        # the first four bytes of an extension. Its rest is encrypted.
        size = _HEADER.size + 4 * (flags & 0x0F) + (4 if has_extension else 0)
        header = raw[:size]
        body = self._cipher.decrypt(header, raw[size:])
        if not body:
            return None
        end = len(body) - body[-1] if has_padding else len(body)
        start = 4 * int.from_bytes(header[-2:]) if has_extension else 0
        return Received(ssrc, number, moment, body[start:end])
