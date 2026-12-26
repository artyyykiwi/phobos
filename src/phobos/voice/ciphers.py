"""Encrypts the line between the bot and Discord's server.

This is not the end-to-end encryption. Discord can read what is inside,
and there it finds sound that only the people in the call can read.
"""

from collections.abc import Callable, Sequence
from typing import Final, NamedTuple

from phobos import errors

try:
    from nacl import bindings
    from nacl import exceptions
except ImportError as error:
    raise ImportError(
        "phobos.voice needs the package pynacl. Install Phobos with its "
        "extra `voice`."
    ) from error

type _Method = Callable[[bytes, bytes | None, bytes, bytes], bytes]

_COUNTER_BYTES: Final = 4
_TAG_BYTES: Final = 16  # Every mode adds this proof of who wrote it.


class _Mode(NamedTuple):
    """One way to encrypt."""

    encrypt: _Method
    decrypt: _Method
    nonce_bytes: int


_AES: Final = "aead_aes256_gcm_rtpsize"
_XCHACHA: Final = "aead_xchacha20_poly1305_rtpsize"
_MODES: Final = {
    _AES: _Mode(
        bindings.crypto_aead_aes256gcm_encrypt,
        bindings.crypto_aead_aes256gcm_decrypt,
        bindings.crypto_aead_aes256gcm_NPUBBYTES,
    ),
    _XCHACHA: _Mode(
        bindings.crypto_aead_xchacha20poly1305_ietf_encrypt,
        bindings.crypto_aead_xchacha20poly1305_ietf_decrypt,
        bindings.crypto_aead_xchacha20poly1305_ietf_NPUBBYTES,
    ),
}


def choose(offered: Sequence[str]) -> str:
    """Returns the best way that Discord and this computer know.

    Raises:
        errors.VoiceClosedError: There is none.
    """
    if _AES in offered and _has_aes():
        return _AES
    if _XCHACHA in offered:
        return _XCHACHA
    raise errors.VoiceClosedError(
        f"Discord offers only {', '.join(offered) or 'no way'} to encrypt the "
        "line, and Phobos knows none of it. Update Phobos."
    )


class Cipher:
    """Encrypts and decrypts what is behind the header of a packet."""

    def __init__(self, mode: str, key: bytes) -> None:
        """Starts to count at 0.

        Args:
            mode: What `choose` returned.
            key: What Discord sent for it.
        """
        self._mode = _MODES[mode]
        self._key = key
        self._count = 0

    def encrypt(self, header: bytes, body: bytes) -> bytes:
        """Encrypts a body, and protects the header from changes."""
        # After 2.7 years, this raises an error. Counting from 0 again
        # would use a nonce twice, and that breaks the encryption.
        counter = self._count.to_bytes(_COUNTER_BYTES)
        self._count += 1
        nonce = counter.ljust(self._mode.nonce_bytes, b"\0")
        return self._mode.encrypt(body, header, nonce, self._key) + counter

    def decrypt(self, header: bytes, body: bytes) -> bytes | None:
        """Returns the body, or `None` if it is not from Discord."""
        if len(body) < _TAG_BYTES + _COUNTER_BYTES:
            return None
        counter = body[-_COUNTER_BYTES:]
        nonce = counter.ljust(self._mode.nonce_bytes, b"\0")
        try:
            return self._mode.decrypt(
                body[:-_COUNTER_BYTES], header, nonce, self._key
            )
        except exceptions.CryptoError:
            return None


def _has_aes() -> bool:
    """Whether this processor has what AES needs."""
    try:
        Cipher(_AES, bytes(32)).encrypt(b"", b"")
    except exceptions.UnavailableError:
        return False
    return True
