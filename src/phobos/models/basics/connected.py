"""How an object from Discord remembers the client that it came with."""

from __future__ import annotations

from collections.abc import Generator, Iterable, Mapping
import contextlib
import contextvars
import inspect
from typing import TYPE_CHECKING, Any, Final, TypeGuard

import msgspec

from phobos import errors

if TYPE_CHECKING:
    from phobos.models.calls import calls


class Origin:
    """Where objects came from. All objects of one answer share one."""

    __slots__ = ("client", "guild_id")

    def __init__(
        self,
        client: calls.ModelCalls | None = None,
        guild_id: int | None = None,
    ) -> None:
        """Keeps both.

        Args:
            client: What makes the calls.
            guild_id: The server, or None if nobody can be sure of it.
        """
        self.client = client
        self.guild_id = guild_id


_reading = contextvars.ContextVar[Origin | None]("reading", default=None)
"""The origin of the JSON that `base.decode` reads at this moment."""

_NOWHERE: Final = Origin()


class Connected:
    """The base of everything from Discord that can act.

    It adds a slot and no field. So the origin is in no JSON, no `repr`
    and no comparison, and nobody can change it. The slot stays empty
    when msgspec makes the object without `decode`, such as for a copy.
    """

    # A struct accepts one such slot, and only before its first field.
    # That is why everything with an ID has it, through `Unique`.
    __slots__ = ("_origin",)

    def __post_init__(self) -> None:
        """Takes the origin of the JSON that is read right now."""
        origin = _reading.get()
        if origin is not None:
            _SLOT.__set__(self, origin)

    @property
    def _client(self) -> calls.ModelCalls:
        """What makes the calls.

        Raises:
            errors.NotConnectedError: There is none.
        """
        client = find_origin(self).client
        if client is None:
            raise self._cannot_act(
                "has no client",
                "Take one from a REST call, or from an event of a gateway "
                "client with rest=. For any other, models.connect(thing, "
                "rest) makes a copy that can act. A copy has no client, "
                "unless models.replace made it.",
            )
        return client

    @property
    def _server(self) -> int:
        """The ID of the server that this belongs to.

        Raises:
            errors.NotConnectedError: Nobody can be sure of it.
        """
        guild_id = find_guild_id(self)
        if guild_id is None:
            raise self._cannot_act(
                "does not know its server",
                "Say which one it is: models.connect(thing, rest, "
                "guild_id=...).",
            )
        return guild_id

    def _need[T](self, value: T | None, name: str) -> T:
        """Returns a field that Discord did not have to send.

        Raises:
            errors.NotConnectedError: It is not there.
        """
        if value is None:
            raise self._cannot_act(
                f"came without `{name}`",
                "The methods of restful.RESTClient take the ID instead.",
            )
        return value

    def _cannot_act(self, reason: str, advice: str) -> errors.PhobosError:
        """Names the object and the method that somebody called."""
        kind = type(self).__name__
        return errors.NotConnectedError(
            f"This {kind} {reason}, so {kind}.{_find_method(self)}() cannot "
            f"work. {advice}"
        )


class Server(Connected):
    """The base of a server itself. Its own ID is that of the server."""

    __slots__ = ()


_SLOT: Final = vars(Connected)["_origin"]
"""The slot itself. A frozen struct lets nobody else fill it."""


def find_origin(thing: object) -> Origin:
    """Returns the origin, which is empty for an object without one."""
    return getattr(thing, "_origin", _NOWHERE)


def find_server(thing: object) -> int | None:
    """Returns the server that an object or an event names itself."""
    # An invite and an integration can have the whole server instead.
    guild_id: int | None = (
        getattr(thing, "id" if isinstance(thing, Server) else "guild_id", None)
        or getattr(thing, "source_guild_id", None)
        or getattr(getattr(thing, "guild", None), "id", None)
    )
    return guild_id


def find_guild_id(thing: object) -> int | None:
    """Returns the server of an object, or None if nobody is sure."""
    # What the object itself says always wins.
    return find_server(thing) or find_origin(thing).guild_id


@contextlib.contextmanager
def read_from(origin: Origin) -> Generator[None]:
    """Gives this origin to every object that msgspec makes inside."""
    token = _reading.set(origin)
    try:
        yield
    finally:
        _reading.reset(token)


def move(things: object, guild_id: int | None) -> None:
    """Says that some objects are from another server than the rest.

    Only a `__post_init__` may call it. Then `decode` has just made
    these objects, and nobody else has seen them. It does nothing to
    objects that people make themselves.

    Args:
        things: One object or several, with everything in them.
        guild_id: Their server, or None if nobody can be sure of it.
    """
    shared = _reading.get()
    if things and shared is not None:
        _give(things, shared, Origin(shared.client, guild_id))


def replace[T: msgspec.Struct](thing: T, /, **changes: Any) -> T:  # noqa: ANN401
    """Returns a changed copy that can act like the original.

    `msgspec.structs.replace` makes one that cannot.

    Args:
        thing: The object. It stays as it is.
        **changes: The new values, by the names of the fields.
    """
    return _keep(thing, msgspec.structs.replace(thing, **changes))


def copy_as[T: msgspec.Struct](kind: type[T], thing: msgspec.Struct) -> T:
    """Copies an object into a class that has some of the same fields.

    Args:
        kind: The class, such as `Member` for a `GuildMemberAdd`.
        thing: The object. It stays as it is.
    """
    names = kind.__struct_fields__
    return _keep(thing, kind(**{name: getattr(thing, name) for name in names}))


def _keep[T: msgspec.Struct](thing: msgspec.Struct, copy: T) -> T:
    """Gives a copy the origin of its original."""
    if isinstance(copy, Connected):
        _SLOT.__set__(copy, find_origin(thing))
    return copy


def _give(thing: object, old: Origin, new: Origin) -> None:
    """Changes the origin of all objects that still have the old one."""
    if find_origin(thing) is old:
        _SLOT.__set__(thing, new)
    for part in _list_parts(thing):
        _give(part, old, new)


def _list_parts(thing: object) -> Iterable[object]:
    """Returns what is inside an object, a list or a mapping."""
    if isinstance(thing, msgspec.Struct):
        return [getattr(thing, name) for name in thing.__struct_fields__]
    if _is_mapping(thing):
        return thing.values()
    return thing if _is_tuple(thing) else ()


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    """Whether it is one, in a form that all type checkers accept."""
    return isinstance(value, Mapping)


def _is_tuple(value: object) -> TypeGuard[tuple[object, ...]]:
    """Whether it is one, in a form that all type checkers accept."""
    return isinstance(value, tuple)


def _find_method(thing: Connected) -> str:
    """Returns the name of the method that somebody called."""
    name = ""
    frame = inspect.currentframe()
    frame = frame and frame.f_back
    # Its methods can call each other. The first one counts.
    while frame is not None and frame.f_locals.get("self") is thing:
        name = frame.f_code.co_name
        frame = frame.f_back
    return name
