"""Every error that Phobos raises on purpose."""

from collections.abc import Iterable, Mapping, Sequence
import difflib
import math
from typing import Final

_ALIKE = 0.7  # How much of two names must match, from 0 to 1.

_OAUTH_ADVICE: Final[Mapping[str, str]] = {
    "invalid_client": (
        "The client ID or the client secret is wrong. Both are on the page "
        "OAuth2 of your application on "
        "https://discord.com/developers/applications."
    ),
    "invalid_grant": (
        "A code works only once and only for a short time, and only with the "
        "redirect URI and the code verifier that the login began with."
    ),
    "invalid_scope": (
        "Your application may not ask for one of the scopes, or not in this "
        "way."
    ),
    "unauthorized_client": (
        "Your application may not do this. To renew a token without a client "
        "secret, `Public Client` must be on, on its page OAuth2."
    ),
}
"""What to do, by Discord's name for the problem."""


class PhobosError(Exception):
    """The base of all Phobos errors."""


class DecodeError(PhobosError):
    """Discord sent something that Phobos cannot read."""


class NotConnectedError(PhobosError):
    """Something cannot reach Discord.

    A client is used outside its `async with` block. Or an object has no
    client, or does not know its server. `models.connect` helps then.
    """


class AlreadyUsedError(PhobosError):
    """A client is opened again, but it is in use or works only once."""


class PayloadTooLargeError(PhobosError):
    """Discord would refuse something because of its size."""


class GatewayClosedError(PhobosError):
    """Discord closed the gateway, and connecting again cannot help."""

    def __init__(self, code: int, reason: str) -> None:
        """Keeps the code, so that nobody has to read the text."""
        super().__init__(f"Discord closed the gateway with {code}. {reason}")
        self.code = code


class VoiceClosedError(PhobosError):
    """A call is over. Joining again gives a new `VoiceSession`."""

    def __init__(self, reason: str, *, code: int | None = None) -> None:
        """Keeps the code, so that nobody has to read the text.

        Args:
            reason: One sentence that says what happened.
            code: Discord's close code, or `None` if it sent none.
        """
        super().__init__(f"The call is over. {reason}")
        self.code = code


class InvalidMessageError(PhobosError):
    """Discord would refuse this message, so nothing was sent."""

    def __init__(self, problems: Sequence[str]) -> None:
        """Keeps every problem, one text for each."""
        super().__init__(
            f"Discord would refuse this message. {'; '.join(problems)}"
        )
        self.problems: tuple[str, ...] = tuple(problems)


class UnreachableError(PhobosError):
    """The connection failed, and trying again did not help."""


class HTTPError(PhobosError):
    """Discord refused a call."""

    advice: str = ""
    """What people can do about it."""

    def __init__(
        self,
        call: str,
        *,
        status: int,
        code: int,
        text: str,
        advice: str | None = None,
    ) -> None:
        """Keeps what Discord said.

        Args:
            call: What was tried, such as `GET /users/@me`. It must not
                show a token.
            status: The HTTP status.
            code: Discord's own number for the problem, or 0.
            text: Discord's explanation.
            advice: What people can do, if `advice` of the class does
                not fit here.
        """
        if advice is not None:
            self.advice = advice
        number = f"{status}, code {code}" if code else f"{status}"
        # Discord's text for a 401 is `401: Unauthorized`.
        reason = text.removeprefix(f"{status}: ").rstrip(".")
        super().__init__(f"{call}: {number}. {reason}. {self.advice}".strip())
        self.status = status
        self.code = code
        self.text = text


class UnauthorizedError(HTTPError):
    """Discord does not accept the token."""

    advice = (
        "The token is wrong or too old. For a bot, look at DISCORD_TOKEN. "
        "One from an interaction works for 15 minutes."
    )


class ForbiddenError(HTTPError):
    """The bot may not do this."""

    advice = "Give the bot the permission that this needs."


class NotFoundError(HTTPError):
    """What the call names does not exist, or the bot cannot see it."""


class ServerError(HTTPError):
    """Discord has a problem of its own."""

    advice = "This is Discord's fault, so it may work again later."


class RateLimitedError(HTTPError):
    """A limit is in the way for longer than anybody would wait.

    Only the calls for people raise this. A bot waits.
    """

    advice = "Try again later."

    def __init__(
        self, call: str, *, seconds: float, text: str | None = None
    ) -> None:
        """Keeps how long the rest is.

        Args:
            call: What was tried, such as `GET /users/@me`.
            seconds: When to try again.
            text: What happened, if this limit is not from Discord.
        """
        whole = max(math.ceil(seconds), 1)
        unit = "second" if whole == 1 else "seconds"
        super().__init__(
            call,
            status=429,
            code=0,
            text=text or f"Discord wants no such call for {whole} {unit}",
        )
        self.seconds = seconds


class OAuthError(HTTPError):
    """Discord refused to give a token for a person."""

    def __init__(
        self, call: str, *, status: int, error: str, text: str
    ) -> None:
        """Keeps what Discord said.

        Args:
            call: What was tried, such as `POST /oauth2/token`.
            status: The HTTP status.
            error: The short name of the problem, such as
                `invalid_client`.
            text: Discord's explanation.
        """
        super().__init__(
            call,
            status=status,
            code=0,
            text=f"{error}: {text}" if text else error,
            advice=_OAUTH_ADVICE.get(error, ""),
        )
        self.error = error


class LoginNeededError(UnauthorizedError):
    """Discord no longer accepts what a person has allowed.

    The person took it back, or the time is over, or their account is
    blocked. Discord does not say which.
    """

    advice = "Ask the person to log in again."


class MissingScopeError(ForbiddenError):
    """The person did not allow this."""

    advice = "Ask for the scope that this needs when they log in."


class LoginError(PhobosError):
    """Somebody could not log in.

    The text is written for that person.
    """


class LoginCancelledError(LoginError):
    """Somebody pressed Cancel on Discord's page."""


class LoginUnavailableError(LoginError):
    """Nobody can log in now, and that is not the fault of the person.

    Discord does not answer, or the client secret is wrong. The log says
    which.
    """


class NotSharedError(PhobosError):
    """A function asks for a value that nobody shared."""


class SignatureError(PhobosError):
    """A function asks for something that Phobos cannot give it."""


class ListenerError(PhobosError):
    """A listener cannot hear events the way it is written."""


class CommandError(PhobosError):
    """A command, a check or a hook is written the wrong way."""


class ComponentError(PhobosError):
    """A button, a menu or a form is written or used the wrong way."""


class PluginError(PhobosError):
    """A plugin cannot be loaded, reloaded or unloaded now."""


class TaskCancelledError(PhobosError):
    """Code waited for a task, and somebody else cancelled that task."""


class CheckFailedError(PhobosError):
    """A check refuses someone.

    The text is written for that person.
    """

    def __init__(self, text: str = "You cannot do this now.") -> None:
        """Keeps what the person will read."""
        super().__init__(text)


class BadValueError(PhobosError):
    """Someone entered a value that an option refuses.

    The text is written for that person.
    """


class NoValueError(PhobosError, AttributeError):
    """An option has no value, because nobody used the command yet."""


class NotCachedError(PhobosError):
    """A cache is asked for something that it does not keep."""


class SettingsError(PhobosError):
    """The settings cannot be read. The text says what is wrong."""

    def __init__(self, path: str, problems: Sequence[str]) -> None:
        """Keeps every problem, one text for each.

        Args:
            path: The file.
            problems: What is wrong. A text must not show a value,
                because it may be a token.
        """
        super().__init__(f"{path}: {' '.join(problems)}")
        self.problems: tuple[str, ...] = tuple(problems)


class StartError(PhobosError):
    """A bot cannot start like this, so it has not connected."""

    def __init__(self, problems: Sequence[str]) -> None:
        """Keeps every problem, one text for each."""
        lines = "\n".join(f"- {problem}" for problem in problems)
        super().__init__(f"The bot did not start.\n{lines}")
        self.problems: tuple[str, ...] = tuple(problems)


def did_you_mean(written: str, known: Iterable[str]) -> str:
    """Returns ` Did you mean ...?`, or nothing if no name is close.

    Args:
        written: The name that does not exist.
        known: The names that do. The first one wins a tie.
    """

    def likeness(name: str) -> float:
        return difflib.SequenceMatcher(None, written, name).ratio()

    best = max(known, key=likeness, default="")
    return f" Did you mean {best}?" if likeness(best) >= _ALIKE else ""
