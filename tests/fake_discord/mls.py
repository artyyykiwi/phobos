"""What a voice server knows about a group with end-to-end encryption.

The people in a call agree on their keys with MLS (RFC 9420). The server
proposes who comes and who goes, and passes messages on. It never learns
a key, so nothing here can read a sound.
"""

import enum
import hashlib
from typing import Final

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

_VERSION: Final = (1).to_bytes(2)
_PUBLIC_MESSAGE: Final = (1).to_bytes(2)
_FROM_OUTSIDE: Final = b"\x02" + (0).to_bytes(4)
_BASIC_CREDENTIAL: Final = (1).to_bytes(2)
_PROPOSAL: Final = b"\x02"
_REFERENCE: Final = 2


class Kind(enum.IntEnum):
    """What a proposal wants."""

    ADD = 1
    REMOVE = 3


class Reader:
    """Reads the binary format of MLS from the front."""

    def __init__(self, raw: bytes) -> None:
        """Starts at the first byte."""
        self._raw = raw
        self.position = 0

    @property
    def is_at_end(self) -> bool:
        """Whether nothing is left."""
        return self.position == len(self._raw)

    def take(self, size: int) -> bytes:
        """Returns the next bytes."""
        self.position += size
        if self.position > len(self._raw):
            raise ValueError("The message ends too early.")
        return self._raw[self.position - size : self.position]

    def number(self, size: int) -> int:
        """Reads a number with so many bytes."""
        return int.from_bytes(self.take(size))

    def vector(self) -> bytes:
        """Reads bytes that have their length in front."""
        first = self.number(1)
        size = first & 0x3F
        for _ in range((1 << (first >> 6)) - 1):
            size = size << 8 | self.number(1)
        return self.take(size)


def vector(raw: bytes) -> bytes:
    """Puts the length in front, in one, two or four bytes."""
    if len(raw) < 1 << 6:
        return len(raw).to_bytes(1) + raw
    if len(raw) < 1 << 14:
        return (len(raw) | 1 << 14).to_bytes(2) + raw
    return (len(raw) | 2 << 30).to_bytes(4) + raw


class Proposal:
    """One person who should come or go."""

    def __init__(self, kind: Kind, user_id: int, message: bytes) -> None:
        """Keeps the message as it is sent."""
        self.kind = kind
        self.user_id = user_id
        self.message = message
        label = vector(b"MLS 1.0 Proposal Reference")
        content = vector(message[len(_VERSION) :])
        self.reference = hashlib.sha256(label + content).digest()


class Commit:
    """The public part of a message with which somebody changes a group."""

    def __init__(self, raw: bytes) -> None:
        """Splits the message, because a welcome may follow the commit."""
        reader = Reader(raw)
        reader.take(4)  # The version, and that it is a public message.
        reader.vector()  # The group.
        self.epoch = reader.number(8)
        reader.take(5)  # The sender.
        reader.vector()  # Data that nobody uses.
        reader.take(1)  # That it is a commit.
        self.references = self._read_references(Reader(reader.vector()))
        if reader.number(1):
            self._skip_path(reader)
        for _ in ("signature", "confirmation", "membership"):
            reader.vector()
        self.message = raw[: reader.position]
        self.welcome = raw[reader.position :]

    @staticmethod
    def _read_references(reader: Reader) -> list[bytes]:
        """Reads which proposals the commit accepts."""
        references = []
        while not reader.is_at_end:
            if reader.number(1) != _REFERENCE:
                raise ValueError("A commit may only name known proposals.")
            references.append(reader.vector())
        return references

    @staticmethod
    def _skip_path(reader: Reader) -> None:
        """Skips the new keys of the one who commits."""
        reader.vector()
        reader.vector()
        reader.take(2)
        reader.vector()
        for _ in range(5):  # What the client can do.
            reader.vector()
        reader.take(1)
        for _ in ("parent", "extensions", "signature", "nodes"):
            reader.vector()


class Group:
    """Who is in the group. The server changes it with proposals only."""

    def __init__(self, channel_id: int) -> None:
        """Starts without anybody."""
        self._id = channel_id.to_bytes(8)
        self._key = ec.generate_private_key(ec.SECP256R1())
        self.restart()

    def restart(self) -> None:
        """Forgets everyone, because nobody may keep the keys alone."""
        self.epoch = 0
        """It is 0 until the first commit makes a real group."""

        self.members: list[int | None] = []
        """Everyone has a place. A place can become free again."""

        self.proposals: list[Proposal] = []
        """What the next commit must do."""

    @property
    def sender(self) -> bytes:
        """How the clients recognize the server's proposals."""
        point = self._key.public_key().public_bytes(
            serialization.Encoding.X962,
            serialization.PublicFormat.UncompressedPoint,
        )
        return vector(point) + _BASIC_CREDENTIAL + vector(b"voice")

    def add(self, user_id: int, key_package: bytes) -> Proposal:
        """Proposes a new member."""
        return self._propose(Kind.ADD, user_id, key_package)

    def remove(self, user_id: int) -> Proposal:
        """Proposes that a member goes."""
        place = self.members.index(user_id)
        return self._propose(Kind.REMOVE, user_id, place.to_bytes(4))

    def accept(self, commit: Commit, user_id: int) -> list[int] | None:
        """Moves the group on.

        Returns:
            Who is new, or `None` if the commit is too late or does not
            do everything that was proposed.
        """
        wanted = {
            proposal.reference: proposal
            for proposal in self.proposals
            if self.epoch or proposal.user_id != user_id
        }
        if commit.epoch != self.epoch or set(commit.references) != set(wanted):
            return None
        if not self.epoch:
            self.members = [user_id]  # The one who makes the group.
        accepted = [wanted[reference] for reference in commit.references]
        for proposal in accepted:
            if proposal.kind is Kind.REMOVE:
                self.members[self.members.index(proposal.user_id)] = None
        while self.members and self.members[-1] is None:
            self.members.pop()
        added = [each.user_id for each in accepted if each.kind is Kind.ADD]
        for user in added:
            if None in self.members:
                self.members[self.members.index(None)] = user
            else:
                self.members.append(user)
        self.epoch += 1
        self.proposals.clear()
        return added

    def withdraw(self, user_id: int) -> list[Proposal]:
        """Forgets the proposals for somebody who left before a commit."""
        gone = [each for each in self.proposals if each.user_id == user_id]
        for proposal in gone:
            self.proposals.remove(proposal)
        return gone

    def _propose(self, kind: Kind, user_id: int, body: bytes) -> Proposal:
        """Signs a proposal."""
        content = (
            vector(self._id)
            + self.epoch.to_bytes(8)
            + _FROM_OUTSIDE
            + vector(b"")
            + _PROPOSAL
            + kind.to_bytes(2)
            + body
        )
        message = _VERSION + _PUBLIC_MESSAGE + content
        label = vector(b"MLS 1.0 FramedContentTBS")
        signature = self._key.sign(
            label + vector(message), ec.ECDSA(hashes.SHA256())
        )
        proposal = Proposal(kind, user_id, message + vector(signature))
        self.proposals.append(proposal)
        return proposal
