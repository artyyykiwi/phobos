"""Forms that open in front of a person, as classes or functions."""

import abc
from collections.abc import Callable, Mapping
from typing import Any, ClassVar, Final, Unpack, override

from phobos import errors
from phobos import events
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import models
from phobos import options as options_lib
from phobos import signatures
from phobos.components import base
from phobos.components import fields as fields_lib

_TITLE: Final = 45
_MOST_FIELDS: Final = 5

_TAKEN: Final = ("name", "title", "state_type")
"""Python cannot see these on `Form`, because they have no value."""


class Form[S: models.Model](base.StatefulComponent[S]):
    """A form. `context.open_form(ReasonForm.build(...))` opens it.

    Write the fields into the class, such as
    `reason = components.TextField("Why?")`. In `submit`, `self.reason`
    is what the person entered.
    """

    type_name = "form"

    title: str
    """What stands above the form, up to 45 characters."""

    fields: ClassVar[Mapping[str, fields_lib.Field[Any]]] = {}
    """What it asks for, from top to bottom. Phobos fills this in."""

    def __init_subclass__(cls) -> None:
        """Collects the fields, so a mistake shows up at once.

        Raises:
            errors.ComponentError: A field has a name that is taken.
        """
        super().__init_subclass__()
        found: dict[str, fields_lib.Field[Any]] = options_lib.find_in_class(
            cls, fields_lib.Field
        )
        for name in found:
            if hasattr(Form, name) or name in _TAKEN:
                raise errors.ComponentError(
                    f"{cls.__name__}.{name} cannot be a field, because every "
                    f"form has its own {name!r}. Rename the field."
                )
        cls.fields = found

    @abc.abstractmethod
    async def submit(self, context: interactions.Context, state: S) -> None:
        """Does the work after the person sent the form.

        If the form came from a button or a menu, `context.update`
        changes the message with it.
        """

    @classmethod
    def build(cls, state: S) -> interactions.FormPayload:
        """Makes the form for `context.open_form`.

        Args:
            state: What `submit` gets.

        Raises:
            errors.PayloadTooLargeError: The state is too large.
            errors.ComponentError: A value cannot travel in it.
        """
        return interactions.FormPayload(
            custom_id=base.pack(cls, state, cls.state_type),
            title=cls.title,
            components=tuple(
                field.build(name) for name, field in cls.fields.items()
            ),
        )

    def fill_in(self, answers: Mapping[str, Any]) -> None:
        """Keeps what someone entered. Call this only on a copy."""
        vars(self).update(answers)

    @override
    def fits(self, event: events.InteractionCreate) -> bool:
        return event.type is models.InteractionType.MODAL_SUBMIT

    @override
    async def receive(
        self, context: interactions.Context, event: events.InteractionCreate
    ) -> None:
        state = base.unpack(self, event.data.custom_id, self.state_type)
        parts, nothing = event.data.fields, models.FormPart()
        self.fill_in(
            {
                name: field.read(parts.get(name, nothing), event.data.resolved)
                for name, field in self.fields.items()
            }
        )
        await self.submit(context, state)

    @override
    def validate(self) -> None:
        super().validate()
        base.check_methods(self, "submit", called_by="receive")
        try:
            title = getattr(type(self), "title", "")
            fields_lib.check_text("title", title, _TITLE, needed=True)
        except ValueError as error:
            raise base.mistake(self, str(error)) from None
        if not 1 <= len(self.fields) <= _MOST_FIELDS:
            raise base.mistake(
                self,
                f"it has {len(self.fields)} fields, but Discord allows 1 to "
                f"{_MOST_FIELDS}, such as reason = "
                'components.TextField("Why?").',
            )


class FunctionForm[S: models.Model](hooks_lib.FunctionBased, Form[S]):
    """A form made of a function. `components.form` makes one."""

    def __init__(
        self,
        function: base.StateFunction[S],
        settings: hooks_lib.BaseSettings,
    ) -> None:
        """Reads the function.

        Raises:
            errors.SignatureError: Phobos could not call the function,
                or a parameter has another type.
        """
        self._function = signatures.SharedFunction(
            function,
            given=(interactions.Context, self.state_type),
            named={
                name: field.answer_type for name, field in self.fields.items()
            },
        )
        super().__init__(self._function.name, settings)
        self._answers: Mapping[str, Any] = {}

    @override
    def fill_in(self, answers: Mapping[str, Any]) -> None:
        self._answers = answers

    @override
    async def submit(self, context: interactions.Context, state: S) -> None:
        await self._function.call(
            self._values, context, state, **self._answers
        )

    @override
    def list_needs(self) -> list[Mapping[str, type]]:
        return [self._function.needs, *super().list_needs()]


def form[S: models.Model](
    name: str,
    title: str,
    state_type: type[S],
    *,
    fields: Mapping[str, fields_lib.Field[Any]],
    **settings: Unpack[hooks_lib.BaseSettings],
) -> Callable[[base.StateFunction[S]], FunctionForm[S]]:
    """Makes a form of the function below it.

    The function gets the context, the state, and each answer by the
    name of its field. This does not add it anywhere.

    Args:
        name: Comes back with the form. People never see it.
        title: What stands above the form.
        state_type: The class of the state, such as `components.Empty`.
        fields: What it asks for, such as
            `{"reason": components.TextField("Why?")}`.
        **settings: See `hooks.BaseSettings`.

    Raises:
        errors.SignatureError: Phobos could not call the function, or a
            parameter has another type.
    """
    look = (name, title, state_type)

    def make(function: base.StateFunction[S]) -> FunctionForm[S]:
        class Made(FunctionForm[S]):
            """`build` looks at the class, so each form has its own."""

            name, title, state_type = look

        Made.fields = fields
        return Made(function, settings)

    return make
