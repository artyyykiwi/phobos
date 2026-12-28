"""Cookies as plain data, for every web framework."""

from collections.abc import Iterator, Mapping, Sequence
import datetime
from typing import Any, TypedDict, TypeGuard, override

import msgspec

from phobos import models


class CookieAttributes(TypedDict):
    """The rules for a cookie. Web frameworks use the same names."""

    max_age: int
    """How many seconds the browser keeps it. With 0, it is deleted."""

    path: str
    secure: bool
    httponly: bool
    # Every framework takes "lax", but their types want different texts.
    samesite: Any
    """Always the text `lax`."""


class Cookie(msgspec.Struct, frozen=True, kw_only=True):
    """A cookie for your answer to a visitor.

    Give it to the answer of your web framework:

        response.set_cookie(
            cookie.name, cookie.value, **cookie.attributes
        )
    """

    name: str
    value: str
    """Empty when the browser has to delete it. Never log it."""

    attributes: CookieAttributes

    @override
    def __repr__(self) -> str:
        # Who has the value of a session is that person.
        return f"Cookie(name={self.name!r}, value='***')"

    @override
    def __rich_repr__(self) -> list[tuple[str, Any]]:
        return [("name", self.name), ("value", "***")]


def write(
    name: str, value: str, *, lifetime: datetime.timedelta, is_secure: bool
) -> Cookie:
    """Makes a cookie that no script and no other website can read."""
    return Cookie(
        name=name,
        value=value,
        attributes=CookieAttributes(
            max_age=int(lifetime.total_seconds()),
            path="/",
            secure=is_secure,
            httponly=True,
            # Strict would hide it from the one who comes from Discord.
            samesite="lax",
        ),
    )


def delete(name: str, *, is_secure: bool) -> Cookie:
    """Makes a cookie that deletes the one with this name."""
    return write(name, "", lifetime=datetime.timedelta(), is_secure=is_secure)


def read(header: str | Sequence[str] | None) -> Mapping[str, models.Secret]:
    """Reads the header `Cookie` of a request.

    Phobos does this itself, because some web frameworks clean the
    names. Then another website below the same domain can plant a
    cookie: the browser sees a harmless name, and the framework a
    protected one.

    Raises:
        ValueError: These are the cookies that a framework has read.
    """
    found: dict[str, models.Secret] = {}
    twice: set[str] = set()
    for name, value in _split(header):
        if name in found:
            twice.add(name)
        found[name] = models.Secret(value)
    # One of the two is planted, and nobody knows which.
    return {name: found[name] for name in found if name not in twice}


def read_names(header: str | Sequence[str] | None) -> frozenset[str]:
    """Returns every name, also those that came twice."""
    return frozenset(name for name, _ in _split(header))


def _split(header: str | Sequence[str] | None) -> Iterator[tuple[str, str]]:
    if header is None:
        return
    several = [header] if isinstance(header, str) else header
    if not _are_texts(several):
        raise ValueError(
            "Phobos needs the text of the header, and not the cookies that "
            'your framework has read: request.headers.get("Cookie"). In '
            "FastAPI, Starlette and Quart, it is "
            'request.headers.getlist("cookie").'
        )
    for text in several:
        for part in text.split(";"):
            name, _, value = part.strip(" \t").partition("=")
            yield name, value


def _are_texts(value: object) -> TypeGuard[Sequence[str]]:
    return _is_sequence(value) and all(isinstance(each, str) for each in value)


def _is_sequence(value: object) -> TypeGuard[Sequence[object]]:
    return isinstance(value, Sequence)
