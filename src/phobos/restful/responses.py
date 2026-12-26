"""What Discord sends back, and what it says when it refuses."""

from collections.abc import Iterator, Mapping
import enum
import http
from typing import Any, Final, TypeGuard

import msgspec

from phobos import errors
from phobos.restful import routes

_KINDS: Final[Mapping[int, type[errors.HTTPError]]] = {
    http.HTTPStatus.UNAUTHORIZED: errors.UnauthorizedError,
    http.HTTPStatus.FORBIDDEN: errors.ForbiddenError,
    http.HTTPStatus.NOT_FOUND: errors.NotFoundError,
}


class Response(msgspec.Struct, frozen=True, kw_only=True):
    """What came back for one try, read to its end."""

    status: int
    headers: Mapping[str, str]
    body: bytes = b""

    @property
    def is_good(self) -> bool:
        """Whether Discord did what it was asked to do."""
        return self.status < http.HTTPStatus.MULTIPLE_CHOICES


class Scope(enum.Enum):
    """Which calls have to wait after a 429."""

    ROUTE = enum.auto()
    BOT = enum.auto()
    """All that count for the total, so not answers to interactions."""

    ADDRESS = enum.auto()
    """Really all of them."""


class Wait(msgspec.Struct, frozen=True, kw_only=True):
    """How long to wait after a 429."""

    seconds: float
    scope: Scope


class _Refusal(msgspec.Struct, frozen=True, kw_only=True):
    """Discord's explanation. See "Error Messages" in its reference."""

    message: str | None = None
    code: int | None = None
    errors: Any = None
    retry_after: float | None = None
    is_global: bool | None = msgspec.field(default=None, name="global")


def read_error(route: routes.Route, response: Response) -> errors.HTTPError:
    """Turns a response that is not good into an error."""
    refusal = _read(response)
    kind = _KINDS.get(response.status, errors.HTTPError)
    if response.status >= http.HTTPStatus.INTERNAL_SERVER_ERROR:
        kind = errors.ServerError
    text = refusal.message or "Discord gave no reason."
    details = " ".join(_list_details(refusal.errors))
    return kind(
        str(route),
        status=response.status,
        code=refusal.code or 0,
        text=f"{text}: {details}" if details else text,
    )


def read_wait(response: Response) -> Wait | None:
    """Reads how long to wait after a 429, if this is one."""
    if response.status != http.HTTPStatus.TOO_MANY_REQUESTS:
        return None
    refusal = _read(response)
    if refusal.retry_after is not None:
        return Wait(
            seconds=refusal.retry_after,
            scope=Scope.BOT if refusal.is_global else Scope.ROUTE,
        )
    # Without Discord's own JSON, this comes from the guard in front of
    # Discord, and it stops everything from this address.
    try:
        seconds = float(response.headers["Retry-After"])
    except (KeyError, ValueError):
        return None
    return Wait(seconds=seconds, scope=Scope.ADDRESS)


def _read(response: Response) -> _Refusal:
    try:
        return msgspec.json.decode(response.body, type=_Refusal)
    except msgspec.DecodeError:
        return _Refusal()  # An error page, made for people.


def _list_details(node: object, path: str = "") -> Iterator[str]:
    """Finds the text for each wrong field, however deep it is."""
    if not _is_object(node):
        return
    for name, value in node.items():
        if name != "_errors":
            yield from _list_details(value, f"{path}.{name}".strip("."))
        elif _is_list(value):
            for error in value:
                if _is_object(error):
                    text = str(error.get("message", ""))
                    yield f"{path}: {text}" if path else text


def _is_object(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)
