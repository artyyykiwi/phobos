"""One function that hears one kind of event."""

from collections.abc import Callable, Coroutine, Mapping
from typing import Any, Concatenate, TypeGuard

from phobos import callables
from phobos import errors
from phobos import events
from phobos import shared as shared_lib
from phobos import signatures

type HandlerFunction[E: events.Event] = Callable[
    Concatenate[E, ...], Coroutine[Any, Any, object]
]
"""An `async def` that takes an event, and shared values after it."""


class Handler:
    """A function, its event, and the shared values that it needs."""

    def __init__(
        self, event_type: type[events.Event], function: HandlerFunction[Any]
    ) -> None:
        """Reads the function once, so a call costs nothing extra.

        Raises:
            errors.ListenerError: The function takes another event, or
                `event_type` is no event class.
            errors.SignatureError: Phobos could not call the function.
        """
        signature = signatures.read_handler(function)
        check_event_class(signature.name, event_type)
        if not signature.accepts(event_type):
            names = " or ".join(kind.__name__ for kind in signature.takes)
            raise errors.ListenerError(
                f"{signature.name} gets {event_type.__name__}, but its "
                f"parameter has the type {names}. Change one of them."
            )
        self.event_type = event_type
        self.name: str = signature.name
        self.needs: Mapping[str, type] = signature.shared
        self._function = function

    async def run(
        self, event: events.Event, values: shared_lib.Values
    ) -> None:
        """Calls the function, and closes what was opened for it."""
        async with values.open(self.needs) as given:
            await self._function(event, **given)


def check_event_class(name: str, event_type: object) -> None:
    """Refuses to hear what is no event.

    Args:
        name: What wants to hear it.
        event_type: Should be an event class.

    Raises:
        errors.ListenerError: It is something else.
    """
    if not _is_event_class(event_type):
        raise errors.ListenerError(
            f"{name} cannot hear {callables.describe(event_type)}, because "
            "that is no event class. Use one, such as events.MessageCreate."
        )


def find_event_type(function: HandlerFunction[Any]) -> type[events.Event]:
    """Reads the event from the annotation of the first parameter.

    Raises:
        errors.ListenerError: The annotation is not one event class.
        errors.SignatureError: Phobos could not call the function.
    """
    signature = signatures.read_handler(function)
    kind = signature.takes[0] if len(signature.takes) == 1 else None
    if not _is_event_class(kind):
        raise errors.ListenerError(
            f"{signature.name}: the type of the first parameter must be "
            "one event class. Or name it in the decorator, such as "
            "@listen(events.MessageCreate)."
        )
    return kind


def _is_event_class(value: object) -> TypeGuard[type[events.Event]]:
    """Whether this is an event. Type checkers can miss a mistake."""
    return isinstance(value, type) and issubclass(value, events.Event)
