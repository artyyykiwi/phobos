"""The styles that use a class."""

import abc
from collections.abc import Sequence
from typing import Any, Final, override

from phobos import errors
from phobos import events
from phobos.listeners import handlers
from phobos.listeners import marks

type Subscription = tuple[type[events.Event], handlers.HandlerFunction[Any]]
"""An event class, and the function that hears it."""

_PREFIX = "on_"
_METHODS: Final = {
    _PREFIX + name.lower(): kind
    for name, kind in (*events.KINDS.items(), *events.WEBHOOK_KINDS.items())
}
"""The event for each method name, such as `on_message_create`."""


class Listener:
    """An object whose methods hear events.

    Mark each one with `@listeners.listen`. A subclass can replace one
    method and keep the rest.
    """

    def provide_handlers(self) -> Sequence[Subscription]:
        """Returns every handler of this object."""
        found: list[Subscription] = []
        for name, event_types in marks.find_marks(type(self)).items():
            method = getattr(self, name)
            for event_type in event_types:
                kind = event_type or handlers.find_event_type(method)
                found.append((kind, method))
        return found


class NamedListener(Listener):
    """An object whose methods have the names of events.

    `on_message_create` hears `events.MessageCreate`. Marked methods can
    have any name.
    """

    @override
    def provide_handlers(self) -> Sequence[Subscription]:
        """Returns every handler of this object.

        Raises:
            errors.ListenerError: A method starts with `on_` but fits no
                event.
        """
        owner = type(self)
        marked = marks.find_marks(owner)
        named = [
            (_find_event(owner, name), getattr(self, name))
            for name in dir(owner)
            if name.startswith(_PREFIX)
            and name not in marked
            and callable(getattr(owner, name))
        ]
        return [*super().provide_handlers(), *named]


class EventHandler[E: events.Event](Listener, abc.ABC):
    """An object for one event, with the work in `handle`."""

    event_type: type[E]
    """The same class as in the square brackets."""

    @abc.abstractmethod
    async def handle(self, event: E) -> None:
        """Does the work for one event."""

    @override
    def provide_handlers(self) -> Sequence[Subscription]:
        """Returns every handler of this object.

        Raises:
            errors.ListenerError: The class does not name its event.
        """
        if not hasattr(self, "event_type"):
            raise errors.ListenerError(
                f"{type(self).__name__} names no event. Write it into the "
                "class, such as event_type = events.MessageCreate."
            )
        return [*super().provide_handlers(), (self.event_type, self.handle)]


def _find_event(owner: type, name: str) -> type[events.Event]:
    """Returns the event that a method is named after."""
    if name in _METHODS:
        return _METHODS[name]
    advice = errors.did_you_mean(name, _METHODS) or (
        " Rename it, or mark it with @listeners.listen."
    )
    raise errors.ListenerError(
        f"{owner.__name__}.{name} fits no event.{advice}"
    )
