"""One login, from Discord's page until the person is back."""

import base64
from collections.abc import Mapping
import datetime
import hashlib
import hmac
import logging
import secrets
from typing import Any, Final, Self, TypeGuard, override

import msgspec

from phobos import errors
from phobos import models

_log = logging.getLogger(__name__)

ISSUER: Final = "https://discord.com"
"""How Discord calls itself when it sends a person back."""

LONGEST: Final = datetime.timedelta(minutes=10)
"""How long somebody may stay on Discord's page."""

SHORTEST: Final = 43
"""How long the secrets of a login are. That is 32 random bytes."""

START_AGAIN: Final = (
    "This login did not start in this browser, or it took longer than 10 "
    "minutes. Please start again."
)
_USED: Final = "This login is over or was used before. Please start again."
_CANCELLED: Final = "You did not allow it on Discord's page."
_REFUSED: Final = "Discord did not accept this login."
_LATER: Final = "The login does not work now. Please try again later."

PROBLEMS: Final = (
    errors.HTTPError,
    errors.UnreachableError,
    errors.DecodeError,
)
"""What can go wrong between the website and Discord."""

_EVERYBODY: Final = frozenset({"invalid_client", "unauthorized_client"})
"""What Discord says when the app is wrong, and not one login."""

_LONGEST_CODE: Final = 500
"""Discord's codes are much shorter. Nobody has to ask it for others."""

_SHOWN: Final = 100
"""How much of a text from a stranger goes into the log."""


class LoginAttempt(models.Model, frozen=True, kw_only=True):
    """A login that has started.

    Keep it on your server until the person comes back, in the session
    of this one visitor. `models.encode` and `models.decode` write and
    read it. Never look it up only by the `state` in the address, or a
    stranger can finish their login in the browser of somebody else.
    """

    url: str
    """Discord's page. Send the person there."""

    state: models.Secret
    """Comes back unchanged. It proves that this login is the same."""

    code_verifier: models.Secret | None = None
    """Proves that the program that ends the login has started it.

    None with the scope `ROLE_CONNECTIONS_WRITE`. Discord wants it so.
    """

    redirect_uri: str
    """Where Discord sends the person."""

    started_at: datetime.datetime

    @override
    def __repr__(self) -> str:
        # The address has the state in it.
        return f"LoginAttempt(started_at={self.started_at})"

    @override
    def __rich_repr__(self) -> list[tuple[str, Any]]:
        return [("started_at", self.started_at)]

    def read_code(self, query: Mapping[str, str]) -> models.Secret:
        """Checks the address of a person who came back.

        Args:
            query: What stands in the address after `?`.

        Returns:
            The code for `restful.TokenClient.exchange_code`.

        Raises:
            errors.LoginError: The login cannot go on.
        """
        # Some tools print the variables of a function that failed.
        answer = Answer.read(query)
        del query
        return answer.check(self)


class Answer(msgspec.Struct, frozen=True, kw_only=True):
    """What stands in the address of a person who came back."""

    state: models.Secret
    code: models.Secret
    issuer: str
    problem: str
    description: str

    @classmethod
    def read(cls, query: Mapping[str, str]) -> Self:
        """Takes what matters, and hides what is secret.

        Raises:
            ValueError: Nobody has read the address yet.
        """
        if not _is_read(query):
            kind = type(query).__name__
            del query
            raise ValueError(
                f"Phobos needs what your framework has read, such as "
                f"`request.query_params`, and this is a {kind}. If you have "
                "only the text, write `dict(urllib.parse.parse_qsl(text))`."
            )
        return cls(
            state=models.Secret(query.get("state") or ""),
            code=models.Secret(query.get("code") or ""),
            # Only Discord writes to this address, so this is no proof
            # of anything new. That is why a missing name is fine.
            issuer=query.get("iss", ISSUER),
            problem=query.get("error") or "",
            description=query.get("error_description") or "",
        )

    def check(self, attempt: LoginAttempt) -> models.Secret:
        """Returns the code, if the login can go on.

        Raises:
            errors.LoginError: It cannot.
        """
        age = datetime.datetime.now(datetime.UTC) - attempt.started_at
        if age > LONGEST or not is_same(self.state, attempt.state):
            raise errors.LoginError(START_AGAIN)
        if self.issuer != ISSUER:
            _log.warning(
                "Somebody else answered a login: %s.", _cut(self.issuer)
            )
            raise errors.LoginError(_REFUSED)
        if self.problem == "access_denied":
            raise errors.LoginCancelledError(_CANCELLED)
        if self.problem or not _is_code(self.code):
            # Everybody can write this into their own address bar.
            _log.warning(
                "Discord refused a login: %s. %s",
                _cut(self.problem or "no code"),
                _cut(self.description),
            )
            raise errors.LoginError(_REFUSED)
        return self.code


def _is_read(query: object) -> bool:
    return _is_mapping(query) and all(
        isinstance(query.get(name), str | None)
        for name in ("state", "code", "iss", "error", "error_description")
    )


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    return isinstance(value, Mapping)


def make_secret() -> models.Secret:
    """Makes text that nobody can guess."""
    return models.Secret(secrets.token_urlsafe(32))


def write_challenge(code_verifier: models.Secret) -> str:
    """Writes what Discord may know about a code verifier."""
    raw = hashlib.sha256(code_verifier.reveal().encode()).digest()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def is_same(secret: models.Secret, other: models.Secret) -> bool:
    """Compares two secrets, and its speed tells nothing about them."""
    return hmac.compare_digest(
        secret.reveal().encode(errors="replace"),
        other.reveal().encode(errors="replace"),
    )


def explain(error: errors.PhobosError) -> errors.LoginError:
    """Turns a problem with a login into words for the person.

    Args:
        error: Why there is no token, or why nobody knows whose it is.
    """
    if isinstance(error, errors.RateLimitedError):
        # It may be only for one person, so this is no alarm.
        _log.warning("A login has to wait. %s", error)
        return errors.LoginUnavailableError(_LATER)
    if _hits_everybody(error):
        _log.error("Nobody can log in now. %s", error)
        return errors.LoginUnavailableError(_LATER)
    if isinstance(error, errors.OAuthError) and error.error == "invalid_grant":
        # Everybody can cause this with a wrong code in the address.
        _log.info("A login failed. %s", error)
        return errors.LoginError(_USED)
    _log.warning("Discord refused a login. %s", error)
    return errors.LoginError(_REFUSED)


def _hits_everybody(error: errors.PhobosError) -> bool:
    if isinstance(error, errors.OAuthError):
        return error.error in _EVERYBODY
    is_trouble = isinstance(error, errors.ServerError)
    return is_trouble or not isinstance(error, errors.HTTPError)


def _is_code(code: models.Secret) -> bool:
    text = code.reveal()
    return (
        0 < len(text) <= _LONGEST_CODE
        and text.isascii()
        and text.isprintable()
    )


def _cut(text: str) -> str:
    """Makes text from a stranger safe for the log."""
    return repr(text[:_SHOWN])
