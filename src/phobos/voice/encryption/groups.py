"""The end-to-end encryption, which Discord calls DAVE. No network.

The people in a call form a group that agrees on its keys. Discord only
passes the messages on. davey does the cryptography, and this file knows
what Discord wants to hear after each step.
"""

from collections.abc import Iterable, Sequence
import logging
from typing import Final

from phobos import errors
from phobos import models
from phobos.voice.gateway import frames

try:
    import davey
except ImportError as error:
    raise ImportError(
        "phobos.voice needs the package davey. Install Phobos with its "
        "extra `voice`."
    ) from error

_log = logging.getLogger(__name__)

NEWEST_VERSION: Final = davey.DAVE_PROTOCOL_VERSION
"""The newest version of the encryption that davey speaks."""

_NEW_GROUP: Final = 1
_AT_ONCE: Final = 0
_REVOKE: Final = b"\x01"


class Group:
    """The bot's place among the people who share the keys."""

    def __init__(self, *, user_id: int, channel_id: int) -> None:
        """Starts without keys.

        Args:
            user_id: The bot.
            channel_id: The voice channel. It names the group.
        """
        self._user_id = user_id
        self._channel_id = channel_id
        self._is_off = False
        self._dave = davey.DaveSession(NEWEST_VERSION, user_id, channel_id)

    @property
    def can_encrypt(self) -> bool:
        """Whether the others can decrypt what the bot sends now.

        davey also has `ready`, but that is true too early: before
        Discord tells everyone to use the new keys.
        """
        return self._dave.can_encrypt

    @property
    def privacy_code(self) -> str | None:
        """30 digits that everybody in the same group has."""
        return self._dave.voice_privacy_code

    def encrypt(self, opus: bytes) -> bytes:
        """Encrypts a sound. Look at `can_encrypt` first."""
        return self._dave.encrypt_opus(opus)

    def decrypt(self, user_id: int, sound: bytes) -> bytes | None:
        """Decrypts a sound.

        Returns:
            The Opus frame, or `None` if the bot has no key for it. That
            is normal for a moment, when somebody joins or leaves.
            Sound without encryption is refused too.
        """
        try:
            return self._dave.decrypt(user_id, davey.MediaType.audio, sound)
        except ValueError as error:
            _log.debug(
                "Channel %d: Dropped a sound from %d. %s",
                self._channel_id,
                user_id,
                error,
            )
            return None

    def start(self, version: int) -> Sequence[frames.Command]:
        """Asks to join a new group.

        Args:
            version: What Discord chose. 0 means no encryption, so there
                is no group.

        Returns:
            What to send to Discord.

        Raises:
            errors.VoiceClosedError: davey does not know this version.
        """
        _check(version)
        if version == 0:
            self._prepare(_AT_ONCE, version)
            return []
        self._dave.reinit(version, self._user_id, self._channel_id)
        package = self._dave.get_serialized_key_package()
        return [frames.KeyPackage(data=package)]

    def handle(
        self, frame: frames.Frame, people: Iterable[int]
    ) -> Sequence[frames.Command]:
        """Does what Discord asks. Other frames change nothing.

        Args:
            frame: Anything from Discord.
            people: Who is in the call. The bot refuses everyone else.

        Returns:
            What to answer.

        Raises:
            errors.DecodeError: The frame does not have Discord's form.
            errors.VoiceClosedError: Discord wants a version that davey
                does not know.
        """
        allowed = [self._user_id, *people]
        try:
            return self._handle(frame, allowed)
        except (ValueError, OverflowError) as error:
            _log.warning(
                "Channel %d: Discord's step %d for the encryption did not "
                "work. %s",
                self._channel_id,
                frame.opcode,
                error,
            )
            return []

    def _handle(
        self, frame: frames.Frame, allowed: list[int]
    ) -> Sequence[frames.Command]:
        """Chooses what to do."""
        raw = bytes(frame.payload)
        if frame.opcode == frames.Opcode.EXTERNAL_SENDER:
            self._dave.set_external_sender(raw)
        elif frame.opcode == frames.Opcode.PREPARE_EPOCH:
            return self._change(models.decode(raw, frames.PrepareEpoch))
        elif frame.opcode == frames.Opcode.PROPOSALS:
            return self._vote(raw, allowed)
        elif frame.opcode in (
            frames.Opcode.ANNOUNCE_COMMIT,
            frames.Opcode.WELCOME,
        ):
            return self._move_on(frame.opcode, raw, allowed)
        elif frame.opcode == frames.Opcode.PREPARE_TRANSITION:
            step = models.decode(raw, frames.PrepareTransition)
            return self._prepare(step.transition_id, step.protocol_version)
        elif frame.opcode == frames.Opcode.EXECUTE_TRANSITION:
            now = models.decode(raw, frames.ExecuteTransition)
            self._dave.execute_transition(now.transition_id)
        return []

    def _change(self, step: frames.PrepareEpoch) -> Sequence[frames.Command]:
        """Starts over, or uses another version with the same group."""
        if step.epoch == _NEW_GROUP:
            return self.start(step.protocol_version)
        _check(step.protocol_version)
        if step.epoch == self._dave.epoch:
            return self._prepare(
                step.transition_id or _AT_ONCE, step.protocol_version
            )
        return []  # A commit follows, and the answer belongs to it.

    def _vote(self, raw: bytes, allowed: list[int]) -> list[frames.Command]:
        """Accepts who comes and who goes, and writes the next step.

        Everyone in the group writes one. Discord takes the first.
        """
        operation = (
            davey.ProposalsOperationType.revoke
            if raw[:1] == _REVOKE
            else davey.ProposalsOperationType.append
        )
        answer = self._dave.process_proposals(operation, raw[1:], allowed)
        if answer is None:
            return []
        data = answer.commit + (answer.welcome or b"")
        return [frames.CommitWelcome(data=data)]

    def _move_on(
        self, opcode: int, raw: bytes, allowed: list[int]
    ) -> Sequence[frames.Command]:
        """Takes the next step with the group, or enters it."""
        transition_id, message = int.from_bytes(raw[:2]), raw[2:]
        version = self._dave.protocol_version
        try:
            if opcode == frames.Opcode.WELCOME:
                self._dave.process_welcome(message, allowed)
            elif not self._dave.process_commit(message):
                return []
            return self._prepare(transition_id, version)
        except ValueError as error:
            _log.warning(
                "Channel %d: Lost the encryption group, so the bot joins "
                "again. %s",
                self._channel_id,
                error,
            )
            return [
                frames.InvalidCommitWelcome(transition_id=transition_id),
                *self.start(version),
            ]

    def _prepare(
        self, transition_id: int, version: int
    ) -> Sequence[frames.Command]:
        """Gets ready for other keys, and tells Discord."""
        if version == 0 and not self._is_off:
            _log.warning(
                "Channel %d: This call has no end-to-end encryption. Phobos "
                "sends no sound until it is on again. Discord does not "
                "promise it for stage channels.",
                self._channel_id,
            )
        self._is_off = version == 0
        self._dave.prepare_transition(transition_id, version)
        if transition_id == _AT_ONCE:
            return []  # davey uses the keys already.
        return [frames.TransitionReady(transition_id=transition_id)]


def _check(version: int) -> None:
    """Raises if davey does not know this version."""
    if not 0 <= version <= NEWEST_VERSION:
        raise errors.VoiceClosedError(
            f"Discord wants version {version} of the end-to-end encryption, "
            f"and davey ends at {NEWEST_VERSION}. Update davey."
        )
