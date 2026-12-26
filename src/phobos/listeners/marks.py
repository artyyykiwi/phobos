"""The decorator that marks methods as handlers."""

from collections.abc import Callable, Coroutine
from typing import Any, Concatenate, Protocol, overload

from phobos import errors
from phobos import events

_MARK = "__phobos_events__"


class Marker[E: events.Event](Protocol):
    """Marks a method that takes this event, and nothing else."""

    def __call__[S, **P, R](
        self, method: Callable[Concatenate[S, E, P], Coroutine[Any, Any, R]], /
    ) -> Callable[Concatenate[S, E, P], Coroutine[Any, Any, R]]:
        """Returns the same method."""
        ...


class OpenMarker(Protocol):
    """Marks a method, and its annotation names the event."""

    def __call__[S, E: events.Event, **P, R](
        self, method: Callable[Concatenate[S, E, P], Coroutine[Any, Any, R]], /
    ) -> Callable[Concatenate[S, E, P], Coroutine[Any, Any, R]]:
        """Returns the same method."""
        ...


@overload
def listen() -> OpenMarker: ...
@overload
def listen[E: events.Event](event_type: type[E], /) -> Marker[E]: ...
@overload
def listen[S, E: events.Event, **P, R](
    method: Callable[Concatenate[S, E, P], Coroutine[Any, Any, R]], /
) -> Callable[Concatenate[S, E, P], Coroutine[Any, Any, R]]: ...
def listen(target: Any = None, /) -> Any:
    """Marks a method of a `Listener`, with or without the event.

    Nothing happens until the object is added to a bot, a plugin or a
    dispatcher. For a function outside a class, use the `listen` of one
    of those.

    Args:
        target: The event class. Without one, the annotation of the
            method names the event. Then `@listen()` and `@listen` are
            the same.

    Raises:
        errors.ListenerError: This is not a method.
    """
    if target is None:
        return listen
    if not isinstance(target, type):
        return _add_mark(target, None)

    def mark(method: Any) -> Any:  # noqa: ANN401 - see `Marker`.
        return _add_mark(method, target)

    return mark


def find_marks(
    owner: type,
) -> dict[str, tuple[type[events.Event] | None, ...]]:
    """Returns the events of each marked method, inherited ones too.

    A method that replaces a marked one keeps its marks, unless it has
    its own. `None` stands for the event in the annotation.
    """
    return {
        name: marks
        for kind in reversed(owner.__mro__)
        for name, value in vars(kind).items()
        if (marks := getattr(value, _MARK, ()))
    }


def _add_mark(method: Any, event_type: type[events.Event] | None) -> Any:  # noqa: ANN401
    """Writes the event onto the function itself."""
    # A function outside a class would wait here forever, unheard.
    place = method.__qualname__.rpartition("<locals>.")[2]
    if "." not in place:
        raise errors.ListenerError(
            f"{place} is not a method, so listeners.listen cannot add it. "
            "Use the listen of a bot, a plugin or a dispatcher."
        )
    marks = getattr(method, _MARK, ())
    setattr(method, _MARK, (*marks, event_type))
    return method
