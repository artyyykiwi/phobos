"""What buttons, menus, pages and forms have in common."""

import abc
from collections.abc import Callable, Coroutine
import logging
from typing import Any, ClassVar, Concatenate, Final, TypeGuard, override

from phobos import errors
from phobos import events
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos.components import states

_log = logging.getLogger(__name__)

type StateFunction[S] = Callable[
    Concatenate[interactions.Context, S, ...], Coroutine[Any, Any, object]
]
"""An `async def` that takes the context, a state and shared values."""

_MOST_DATA: Final = 100
"""How long the `custom_id` of a component can be."""


class Component(hooks_lib.Usable):
    """Everything that can be added: a button, a menu, pages or a form.

    Its `name` comes back with each click. People never see it. If you
    change it, the buttons on old messages stop working.
    """

    type_name: ClassVar[str]
    """What people call this kind of component, such as `button`."""

    @abc.abstractmethod
    def fits(self, event: events.InteractionCreate) -> bool:
        """Whether this event can come from such a component."""

    @abc.abstractmethod
    async def receive(
        self, context: interactions.Context, event: events.InteractionCreate
    ) -> None:
        """Reads the event, and calls the method that people write.

        Raises:
            errors.BadValueError: The data in the event does not fit.
        """

    @override
    def validate(self) -> None:
        """Looks for mistakes. Phobos calls this when you add it.

        Raises:
            errors.ComponentError: Something is missing or wrong.
            errors.CommandError: A check or a hook could not work.
        """
        name = getattr(type(self), "name", "")  # `build` looks there.
        if not states.is_name(name):
            raise mistake(
                self,
                f"{name!r} cannot be its name. Use 1 to 32 English letters, "
                'digits, - or _, such as "delete-yes".',
            )
        check_methods(self, "on_error")
        super().validate()


class StatefulComponent[S: models.Model](Component):
    """A component that carries data, the state.

    The state travels in the message itself, so it is still there after
    a restart. Everybody who sees the message can use the component, and
    can read the state. So compare the person with the state where that
    matters, and keep secrets out of it.

    A state is a `models.Model` with simple fields: IDs, numbers, text,
    enums, and tuples of them. You can add fields with a default later,
    and change their order. After you rename or remove one, people read
    that the button is out of date. A field with
    `msgspec.field(name="old")` has a new name only in the code.
    """

    state_type: type[S]
    """The same class as in the square brackets."""

    @override
    def validate(self) -> None:
        super().validate()
        state_type = getattr(type(self), "state_type", None)
        if not _is_model(state_type):
            raise mistake(
                self,
                "it has no state_type. Write one into the class, such as "
                "state_type = components.Empty.",
            )
        try:
            states.check_kind(state_type)
        except ValueError as error:
            raise mistake(
                self, f"it cannot carry {state_type.__name__}. {error}"
            ) from None


def pack[S: models.Model](
    owner: type[Component], state: S, kind: type[S]
) -> str:
    """Returns the `custom_id` for a state.

    Args:
        owner: The button, menu or form.
        state: What the click brings back.
        kind: The class that reads it again.

    Raises:
        errors.PayloadTooLargeError: The state is too large.
        errors.ComponentError: A value cannot travel in it.
    """
    who = f"The {owner.type_name} {owner.name!r}"
    if not isinstance(state, kind):
        raise errors.ComponentError(
            f"{who} takes the state {kind.__name__}, but got "
            f"{type(state).__name__}."
        )
    try:
        data = states.pack(state, kind)
    except ValueError as error:
        raise errors.ComponentError(
            f"{who} cannot carry {kind.__name__}. {error}"
        ) from None
    custom_id = f"{owner.name}{states.SEPARATOR}{data}"
    if len(custom_id) > _MOST_DATA:
        raise errors.PayloadTooLargeError(
            f"{who} has a custom_id of {len(custom_id)} characters, but "
            f"Discord allows {_MOST_DATA}. The name takes "
            f"{len(owner.name)} of them, and the {kind.__name__} "
            f"{len(data)}. Store large data yourself, and put only its ID "
            "into the state."
        )
    return custom_id


def unpack[S: models.Model](
    component: Component, custom_id: str, kind: type[S]
) -> S:
    """Returns the state that a `custom_id` carries.

    Args:
        component: The button, menu or form with this name.
        custom_id: What Discord sent.
        kind: What to make of the data.

    Raises:
        errors.BadValueError: The data does not fit any more. The text
            is for the person.
    """
    _, _, data = custom_id.partition(states.SEPARATOR)
    try:
        return states.unpack(data, kind)
    except ValueError:  # Its text can show the data, which is private.
        raise refuse(
            component,
            f"Its data does not fit {kind.__name__} any more. Maybe a field "
            "was renamed or removed, or has another type.",
        ) from None


def check_methods(
    component: Component, *names: str, called_by: str | None = None
) -> None:
    """Refuses methods without `async`, or with other parameters.

    Raises:
        errors.ComponentError: One of them could not work.
    """
    hooks_lib.check_methods(
        component.describe(),
        component,
        names,
        error=errors.ComponentError,
        called_by=called_by,
    )


def check_look(component: Component, *parts: models.Component) -> None:
    """Refuses buttons or a menu that Discord would refuse.

    Args:
        component: What makes them.
        *parts: How they look in a row.

    Raises:
        errors.ComponentError: They break a limit.
    """
    try:
        layouts.check(layouts.layout(layouts.row(*parts)))
    except errors.InvalidMessageError as error:
        raise mistake(component, "; ".join(error.problems)) from None


def mistake(component: Component, text: str) -> errors.ComponentError:
    """Builds an error for the programmer. It names the class."""
    return errors.ComponentError(f"{component.describe()}: {text}")


def refuse(component: Component, why: str) -> errors.BadValueError:
    """Writes to the log, and builds a refusal for the person.

    Args:
        component: What the person used.
        why: One sentence for the log, without what people entered.
    """
    kind = component.type_name
    _log.warning("Someone used an old %s %r. %s", kind, component.name, why)
    return errors.BadValueError(f"This {kind} is out of date.")


def _is_model(value: object) -> TypeGuard[type[models.Model]]:
    """Whether this is a class for data."""
    return isinstance(value, type) and issubclass(value, models.Model)
