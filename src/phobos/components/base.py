"""What buttons, menus, pages and forms have in common."""

import abc
from collections.abc import Callable, Collection, Coroutine, Mapping
import logging
import types
import typing
from typing import (
    Any,
    ClassVar,
    Concatenate,
    Final,
    TypeGuard,
    cast,
    override,
)

from phobos import callables
from phobos import errors
from phobos import events
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import signatures
from phobos.components import states

_log = logging.getLogger(__name__)

type StateFunction[S] = Callable[
    Concatenate[interactions.Context, S, ...], Coroutine[Any, Any, object]
]
"""An `async def` that takes the context, a state and shared values."""

type ContextFunction = Callable[
    Concatenate[interactions.Context, ...], Coroutine[Any, Any, object]
]
"""An `async def` that takes the context and shared values."""

_SAME_PEOPLE: Final = (
    "For always the same people, write checks=[hooks.OnlyFor(ID)]."
)
_NOT_HERE: Final[Mapping[str, str]] = {
    "guild_only": "Write checks=[hooks.guild_only].",
    "nsfw": "Discord has that only for a command.",
    "only_for": _SAME_PEOPLE,
}
ADVICE_WITH_OWNER: Final[Mapping[str, str]] = {
    **_NOT_HERE,
    "only_for": (
        "Give it to build, such as build(only_for=context.user). "
        f"{_SAME_PEOPLE}"
    ),
}
"""The `setting_advice` of what `build` can make for one person."""


class Component(hooks_lib.Usable):
    """Everything that can be added: a button, a menu, pages or a form.

    Its `name` comes back with each click. People never see it. If you
    change it, the buttons on old messages stop working.
    """

    type_name: ClassVar[str]
    """What people call this kind of component, such as `button`."""

    setting_advice = _NOT_HERE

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
        for setting, advice in self.setting_advice.items():
            # A form may have a field with this name.
            if isinstance(getattr(self, setting, None), bool):
                raise mistake(self, f"it has no setting {setting}. {advice}")
        if _names_owner(self):
            advice = self.setting_advice.get("only_for", _SAME_PEOPLE)
            raise mistake(
                self,
                "Phobos does not read only_for here, so everybody could use "
                f"it. {advice}",
            )
        super().validate()


class StatefulComponent[S: models.Model](Component):
    """A component that carries data, the state.

    The state travels in the message itself, so it is still there after
    a restart. Everybody who sees the message can read the state, so
    keep secrets out of it. And everybody can use the component. For one
    person, give `only_for` to `build`, or compare the IDs yourself.

    A state is a `models.Model` with simple fields: IDs, numbers, text,
    enums, and tuples of them. You can add fields with a default later,
    and change their order. After you rename or remove one, people read
    that the button is out of date. A field with
    `msgspec.field(name="old")` has a new name only in the code.
    """

    # `validate` refuses a class that has another one in its brackets.
    state_type: type[S] = cast("type[S]", states.Empty)
    """The same class as in the square brackets.

    Leave it out if there is no data.
    """

    @override
    def validate(self) -> None:
        super().validate()
        if unsaid := _find_unsaid_state(type(self)):
            raise mistake(
                self,
                f"it has {unsaid} in its brackets, but it has no state_type. "
                f"Write state_type = {unsaid} into the class too.",
            )
        state_type: object = type(self).state_type
        if not is_model(state_type):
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


class FunctionComponent[S: models.Model](
    hooks_lib.FunctionBased, StatefulComponent[S]
):
    """What buttons, menus and forms have in common as functions."""

    _takes_state: ClassVar[bool] = True
    """Whether the function gets the state after the context."""

    def __init__(
        self,
        function: signatures.Function,
        settings: hooks_lib.BaseSettings,
        *,
        more: tuple[type, ...] = (),
        answers: Mapping[str, object] = {},
    ) -> None:
        """Reads the function.

        Args:
            function: An `async def`.
            settings: What the decorator got.
            more: The types of what comes after the state.
            answers: The types of what comes by its name.

        Raises:
            errors.SignatureError: Phobos could not call the function,
                or it wants another state.
        """
        given = (interactions.Context, *more)
        if self._takes_state:
            given = (interactions.Context, self.state_type, *more)
        else:
            check_no_state(function, answers=answers)
        self._function = signatures.SharedFunction(
            function, given=given, named=answers
        )
        super().__init__(self._function.name, settings)

    async def _call_function(
        self,
        context: interactions.Context,
        state: S,
        /,  # A form can have a field with the name `state`.
        *more: object,
        **answers: object,
    ) -> None:
        """Calls the function with what it asks for."""
        given = (state, *more) if self._takes_state else more
        await self._function.call(self._values, context, *given, **answers)

    @override
    def list_needs(self) -> list[Mapping[str, type]]:
        return [self._function.needs, *super().list_needs()]


def check_no_state(
    function: signatures.Function, *, answers: Collection[str] = ()
) -> None:
    """Refuses a function that wants a state nobody promised.

    Args:
        function: What stands below the decorator.
        answers: The parameters that something else fills.

    Raises:
        errors.SignatureError: The decorator does not name its class.
    """
    name = callables.get_name(function)
    for each in signatures.read_parameters(function)[1:]:
        if each.is_shared or each.name in answers:
            continue
        if is_model(each.type):
            wanted = each.type.__name__
            raise errors.SignatureError(
                f"{name}: it wants the state {wanted}, but the decorator "
                f"names none. Write {wanted} into the decorator too, as the "
                "third one."
            )
        if each.type is object and each.is_required:
            raise errors.SignatureError(
                f"{name}: nothing fills {each.name!r}. If it is the state, "
                "write its class into the decorator, as the third one. If "
                f"the bot shares it, write {each.name}: shared.Shared[...]."
            )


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


def check_names(
    component: Component,
    *made: type[models.KnownComponent],
    instead: Mapping[str, str],
) -> None:
    """Refuses a name that Discord knows and Phobos does not read.

    `options = [...]` in the class of a menu would do nothing, and
    nobody would hear of it. Methods and properties are code of the
    person, so they can have any name. So can a value that this code
    reads.

    Args:
        component: The object with the attributes.
        *made: What `build` makes, with all fields of Discord.
        instead: What people mean by such a name.

    Raises:
        errors.ComponentError: Its class has such a name.
    """
    places = type(component).__mro__
    ours = next(each for each in places if callables.is_from_phobos(each))
    known = {name for each in made for name in each.__struct_fields__}
    known.discard("id")  # Everybody has IDs, and nobody means this one.
    for place in places:
        for name, value in vars(place).items():
            if name not in known or hasattr(ours, name):
                continue
            if not (
                hasattr(value, "__get__")
                or signatures.is_read(component, name)
            ):
                advice = "Remove it, or give it a name of your own."
                if name in instead:
                    advice = f"Write {instead[name]}."
                raise mistake(
                    component,
                    f"Phobos does not read {name!r} here, so it would do "
                    f"nothing. {advice}",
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


def _names_owner(component: Component) -> bool:
    """Whether somebody wrote `only_for = ...` into the class.

    A method and the field of a form can have this name.
    """
    return any(
        "only_for" in vars(place)
        and not hasattr(vars(place)["only_for"], "__get__")
        for place in (component, *type(component).__mro__)
    )


def _find_unsaid_state(kind: type[Component]) -> str:
    """Returns what a class has in its brackets and says nowhere else.

    Python itself ignores the brackets. So without a `state_type`, the
    state would be empty, and `build` would refuse the right one.
    """
    for each in kind.__mro__:
        if "state_type" in vars(each):
            break
        for base in types.get_original_bases(each):
            origin = typing.get_origin(base)
            if isinstance(origin, type) and issubclass(
                origin, StatefulComponent
            ):
                for argument in typing.get_args(base):
                    if argument is not states.Empty and not isinstance(
                        argument, typing.TypeVar
                    ):
                        return str(getattr(argument, "__name__", argument))
    return ""


def is_model(value: object) -> TypeGuard[type[models.Model]]:
    """Whether this is a class for data."""
    return isinstance(value, type) and issubclass(value, models.Model)
