"""Where a call goes, and which limit it belongs to."""

from typing import Final, override

from phobos import models
from phobos.restful import values

_OWNERS: Final = frozenset({"channels", "guilds", "webhooks"})
"""Discord counts separately for each of these."""

_BEFORE_A_TOKEN: Final = frozenset({"interactions", "webhooks"})
"""After one of these, a path has an ID and then a token."""

_BEFORE_A_NAME: Final = frozenset(
    {"activity-instances", "identities", "invites", "reactions", "templates"}
)
"""After one of these, a path has a name or an ID that is no number."""

_IDENTITIES: Final = "application-identities"
"""After this, a path has several names, and maybe `delete`."""

_HIDDEN: Final = "***"


class Route:
    """One call: what to do, and where.

    It never shows a token that is part of the path.
    """

    method: str
    path: str
    """The real path. It may hold a token, so never log it."""

    key: str
    """The same text for every call of this kind, whatever its IDs."""

    major: str
    """Whose limit it is, such as `channels/5`. Empty for nobody's."""

    has_token: bool
    """Whether the path has a token of its own."""

    is_answer: bool
    """Whether this answers an interaction. Then the token is new."""

    def __init__(
        self, method: str, path: str, *, is_answer: bool = False
    ) -> None:
        """Reads the path.

        Args:
            method: Such as `GET`.
            path: Such as `/channels/5/messages`.
            is_answer: Whether it answers an interaction. Some of these
                paths look like the path of a webhook, so only the
                caller knows.

        Raises:
            ValueError: The path does not start with a slash.
        """
        if not path.startswith("/"):
            raise ValueError(
                "The path must start with a slash, such as `/users/@me`."
            )
        parts = path.partition("?")[0].strip("/").split("/")
        self.has_token = parts[0] in _BEFORE_A_TOKEN and bool(parts[2:])
        if self.has_token:
            parts[2] = _HIDDEN
        self.method = method.upper()
        self.path = path
        self.is_answer = is_answer or parts[0] == "interactions"
        self.major = _find_owner(parts)
        self.key = f"{self.method} /{'/'.join(_without_names(parts))}"
        self._shown = f"{self.method} /{'/'.join(parts)}"

    @property
    def is_for_token(self) -> bool:
        """Whether it asks for the token of a person, or ends one."""
        return self.path.startswith("/oauth2/token")

    @override
    def __str__(self) -> str:
        return self._shown

    @override
    def __repr__(self) -> str:
        return f"Route({self._shown!r})"


def to_interaction(interaction_id: int, token: models.Secret) -> Route:
    """Names the call for the first answer to an interaction.

    The path has the token. So nobody may keep it as text, because some
    tools print the variables of a function that failed.
    """
    return Route(
        "POST",
        f"/interactions/{values.number(interaction_id)}/{token.reveal()}"
        "/callback",
    )


def to_answer(
    method: str, application_id: int, token: models.Secret, rest: str = ""
) -> Route:
    """Names a call for an answer that is there, or for one more.

    Args:
        method: Such as `PATCH`.
        application_id: The bot's application.
        token: The token of the interaction.
        rest: How the path goes on, such as `/messages/@original`.
    """
    return Route(
        method,
        f"/webhooks/{values.number(application_id)}/{token.reveal()}{rest}",
        is_answer=True,
    )


def find_guild(path: str) -> int | None:
    """Returns the server that a path is about, if it names one."""
    parts = path.strip("/").removeprefix("users/@me/").split("/")
    kind, _, number = _find_owner(parts).partition("/")
    return int(number) if kind == "guilds" else None


def _find_owner(parts: list[str]) -> str:
    kind, number = (*parts, "", "")[:2]  # A path can be short.
    if kind in _OWNERS and number.isdecimal():
        return f"{kind}/{number}"
    return ""


def _without_names(parts: list[str]) -> list[str]:
    """Replaces everything that differs from call to call."""
    if _IDENTITIES in parts:
        start = parts.index(_IDENTITIES) + 1
        names = [part if part == "delete" else "{}" for part in parts[start:]]
        parts = [*parts[:start], *names]
    before = ["", *parts]
    return [
        "{}" if part.isdecimal() or last in _BEFORE_A_NAME else part
        for last, part in zip(before, parts, strict=False)
    ]
