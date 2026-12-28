"""Signs what a visitor keeps, so that nobody can change it."""

import base64
import binascii
from collections.abc import Sequence
import hashlib
import hmac
from typing import Final

from phobos import models
from phobos.oauth import attempts

SHORTEST: Final = 40
"""How long a key must be. Discord's client secrets are shorter.

Who knows such a secret must not be able to log in as everybody.
"""

_HOW: Final = (
    "Make one with `python -c 'import secrets; "
    "print(secrets.token_urlsafe(32))'` and keep it where you keep your "
    "other secrets."
)


class Key:
    """A secret of the website, in several forms for several jobs."""

    def __init__(self, key: models.Secret, *, place: str) -> None:
        """Prepares the key.

        Args:
            key: At least 40 characters that nobody can guess.
            place: The website and the application. A signature from
                another place is worthless here.

        Raises:
            ValueError: The key is too short.
        """
        text = key.reveal()
        if len(text) < SHORTEST:
            del key, text
            raise ValueError(
                f"The key for the cookies needs {SHORTEST} characters or "
                f"more, and it is not the client secret. {_HOW}"
            )
        # Python can read broken bytes in the environment like this.
        raw = text.encode(errors="surrogatepass")
        self._signing = _derive(raw, f"cookies of {place}")
        self._proving = _derive(raw, "code verifiers")

    def sign(self, name: str, content: bytes) -> str:
        """Returns the content with a signature, for a cookie."""
        text = _write(content)
        return f"{text}.{_write(self._make(name, text))}"

    def read(self, name: str, value: models.Secret) -> bytes | None:
        """Returns the content, or None if this key has not signed it.

        Args:
            name: The name of the cookie. It is signed too, so nobody
                can use one cookie as another.
            value: The value of the cookie.
        """
        text, _, signature = value.reveal().partition(".")
        expected = models.Secret(_write(self._make(name, text)))
        if not attempts.is_same(expected, models.Secret(signature)):
            return None
        try:
            return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
        except (binascii.Error, ValueError):
            return None

    def make_verifier(self, state: models.Secret) -> models.Secret:
        """Makes the code verifier of a login.

        It does not have to stand in the cookie, because it can be made
        again. So who steals the cookie does not have it.
        """
        return models.Secret(_write(_derive(self._proving, state.reveal())))

    def _make(self, name: str, text: str) -> bytes:
        return _derive(self._signing, f"{name}={text}")


def hide_keys(
    key: str | models.Secret | Sequence[str | models.Secret],
) -> tuple[models.Secret, ...]:
    """Makes a list of one key or several that shows none of them."""
    several = [key] if isinstance(key, str | models.Secret) else key or ()
    return tuple(
        models.Secret(each) if isinstance(each, str) else each
        for each in several
    )


def read_keys(keys: Sequence[models.Secret], *, place: str) -> tuple[Key, ...]:
    """Prepares the keys.

    Raises:
        ValueError: There is none, or one is too short.
    """
    if not keys:
        raise ValueError(f"The key for the cookies is missing. {_HOW}")
    return tuple(Key(each, place=place) for each in keys)


def _derive(key: bytes, text: str) -> bytes:
    return hmac.digest(key, text.encode(errors="replace"), hashlib.sha256)


def _write(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")
