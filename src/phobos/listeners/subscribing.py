"""Everything that handlers can be added to."""

import abc
from collections.abc import Callable, Coroutine
import inspect
from typing import Any, Concatenate, Protocol, overload

from phobos import callables
from phobos import errors
from phobos import events
from phobos.listeners import classes
from phobos.listeners import handlers
from phobos.listeners import marks
from phobos.listeners import names


class Registrar[E: events.Event](Protocol):
    """Adds a function that takes this event, and nothing else."""

    def __call__[**P, R](
        self, function: Callable[Concatenate[E, P], Coroutine[Any, Any, R]], /
    ) -> Callable[Concatenate[E, P], Coroutine[Any, Any, R]]:
        """Returns the same function."""
        ...


class OpenRegistrar(Protocol):
    """Adds a function, and its annotation names the event."""

    def __call__[E: events.Event, **P, R](
        self, function: Callable[Concatenate[E, P], Coroutine[Any, Any, R]], /
    ) -> Callable[Concatenate[E, P], Coroutine[Any, Any, R]]:
        """Returns the same function."""
        ...


class Subscriber(abc.ABC):
    """Gives all styles to anything that can `subscribe`.

    A dispatcher starts to listen at once. A plugin can collect its
    handlers first, and subscribe them when it loads.
    """

    @abc.abstractmethod
    def subscribe[E: events.Event](
        self, event_type: type[E], function: handlers.HandlerFunction[E]
    ) -> Callable[[], None]:
        """Calls a function for each event of a class or its subclasses.

        Args:
            event_type: The event, or a group such as `MessageEvent`.
            function: Any `async def` or bound method. After the event,
                it can ask for shared values.

        Returns:
            A function that removes the handler. If the handler runs at
            that moment, it goes on. A second call does nothing.

        Raises:
            errors.ListenerError: The function takes another event, or
                `event_type` is no event class.
            errors.SignatureError: Phobos could not call the function.
        """

    @overload
    def listen(self, /) -> OpenRegistrar: ...

    @overload
    def listen[E: events.Event](
        self, event_type: type[E], /
    ) -> Registrar[E]: ...
    @overload
    def listen[E: events.Event, **P, R](
        self, function: Callable[Concatenate[E, P], Coroutine[Any, Any, R]], /
    ) -> Callable[Concatenate[E, P], Coroutine[Any, Any, R]]: ...
    def listen(self, target: Any = None, /) -> Any:
        """Adds the function below it, with or without the event.

        Args:
            target: The event class. Without one, the annotation of the
                function names the event. Then `@listen()` and `@listen`
                are the same.

        Raises:
            errors.ListenerError: The event is missing or differs, or it
                is only a name.
            errors.SignatureError: Phobos could not call the function.
        """
        if target is None:
            return self.listen
        if isinstance(target, str):
            raise errors.ListenerError(marks.explain_name(target))
        if not isinstance(target, type):
            self.subscribe(handlers.find_event_type(target), target)
            return target

        def add(function: Any) -> Any:  # noqa: ANN401 - see `Registrar`.
            self.subscribe(target, function)
            return function

        return add

    def add_listener(self, listener: classes.Listener) -> Callable[[], None]:
        """Adds every handler of an object, or none after a mistake.

        Args:
            listener: A `Listener`, `NamedListener` or `EventHandler`.

        Returns:
            A function that removes all of them.

        Raises:
            errors.ListenerError: This is no such object, or it has no
                handler, or one of them fits no event.
            errors.SignatureError: Phobos could not call one of them.
        """
        if isinstance(listener, type):
            raise errors.ListenerError(
                f"{listener.__name__} is a class. Add an object, such as "
                f"{listener.__name__}()."
            )
        if problem := _find_problem(listener):
            raise errors.ListenerError(problem)
        found = listener.provide_handlers()
        if not found:
            raise errors.ListenerError(
                f"{type(listener).__name__} has no handler. Mark a method "
                "with @listeners.listen, or extend NamedListener."
            )
        removers: list[Callable[[], None]] = []

        def remove_all() -> None:
            for remove in removers:
                remove()

        try:
            for event_type, function in found:
                removers.append(self.subscribe(event_type, function))
        except Exception:
            remove_all()
            raise
        return remove_all


def _find_problem(listener: object) -> str:
    """Says why this is no listener. Type checkers can miss that."""
    if hasattr(listener, "provide_handlers"):
        return ""
    name = callables.get_name(listener)
    if inspect.isroutine(listener):
        event = names.write_event(name)
        return (
            f"{name} is a function, and add_listener takes an object such as "
            "Greeter(). Write @app.listen() above the function, or call "
            f"subscribe with the event, such as app.subscribe({event}, "
            f"{name})."
        )
    return (
        f"{type(listener).__name__} is no listener. Let the class extend "
        "listeners.Listener."
    )
