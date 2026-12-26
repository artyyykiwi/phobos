"""Every error that Phobos raises on purpose."""

from collections.abc import Sequence


class PhobosError(Exception):
    """The base of all Phobos errors."""


class DecodeError(PhobosError):
    """Discord sent something that Phobos cannot read."""


class NotConnectedError(PhobosError):
    """A client is used outside its `async with` block."""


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


class InvalidMessageError(PhobosError):
    """Discord would refuse this message, so nothing was sent."""

    def __init__(self, problems: Sequence[str]) -> None:
        """Keeps every problem, one text for each."""
        super().__init__(
            f"Discord would refuse this message. {'; '.join(problems)}"
        )
        self.problems = tuple(problems)


class UnreachableError(PhobosError):
    """The connection failed, and trying again did not help."""


class HTTPError(PhobosError):
    """Discord refused a call."""

    advice = ""
    """What people can do about it."""

    def __init__(
        self, call: str, *, status: int, code: int, text: str
    ) -> None:
        """Keeps what Discord said.

        Args:
            call: What was tried, such as `GET /users/@me`. It must not
                show a token.
            status: The HTTP status.
            code: Discord's own number for the problem, or 0.
            text: Discord's explanation.
        """
        number = f"{status}, code {code}" if code else f"{status}"
        reason = text.rstrip(".")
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

    advice = "This is Discord's fault. Try again later."
