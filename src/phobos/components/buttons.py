"""Buttons, as classes or functions."""

import abc
from collections.abc import Callable, Mapping
from typing import Final, Unpack, override

from phobos import events
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import models
from phobos import signatures
from phobos.components import base

_STYLES: Final = (
    models.ButtonStyle.PRIMARY,
    models.ButtonStyle.SECONDARY,
    models.ButtonStyle.SUCCESS,
    models.ButtonStyle.DANGER,
)
"""Only buttons with these tell the bot about a click."""


class Button[S: models.Model](base.StatefulComponent[S]):
    """A button. `build` makes one for a message."""

    type_name = "button"

    label: str
    """What people read on it, up to 80 characters."""

    style: models.ButtonStyle = models.ButtonStyle.SECONDARY

    @abc.abstractmethod
    async def click(self, context: interactions.Context, state: S) -> None:
        """Does the work, and answers if there is something to say.

        `context.update` changes the message with the button.
        """

    @classmethod
    def build(cls, state: S) -> models.Button:
        """Makes a button for a message. Put it into `layouts.row`.

        Args:
            state: What `click` gets.

        Raises:
            errors.PayloadTooLargeError: The state is too large.
            errors.ComponentError: A value cannot travel in it.
        """
        return cls._draw(base.pack(cls, state, cls.state_type))

    @classmethod
    def _draw(cls, custom_id: str) -> models.Button:
        return models.Button(
            label=cls.label, style=cls.style, custom_id=custom_id
        )

    @override
    def fits(self, event: events.InteractionCreate) -> bool:
        return event.data.component_type is models.ComponentType.BUTTON

    @override
    async def receive(
        self, context: interactions.Context, event: events.InteractionCreate
    ) -> None:
        state = base.unpack(self, event.data.custom_id, self.state_type)
        await self.click(context, state)

    @override
    def validate(self) -> None:
        super().validate()
        base.check_methods(self, "click", called_by="receive")
        if not getattr(type(self), "label", ""):
            raise base.mistake(self, 'it needs a label, such as "Delete".')
        if self.style not in _STYLES:
            raise base.mistake(
                self,
                "Discord tells the bot about a click only when the style is "
                "PRIMARY, SECONDARY, SUCCESS or DANGER. For a link, use "
                "models.Button.",
            )
        base.check_look(self, self._draw(self.name))


class FunctionButton[S: models.Model](hooks_lib.FunctionBased, Button[S]):
    """A button made of a function. `components.button` makes one."""

    def __init__(
        self,
        function: base.StateFunction[S],
        settings: hooks_lib.BaseSettings,
    ) -> None:
        """Reads the function.

        Raises:
            errors.SignatureError: Phobos could not call the function,
                or it wants another state.
        """
        self._function = signatures.SharedFunction(
            function, given=(interactions.Context, self.state_type)
        )
        super().__init__(self._function.name, settings)

    @override
    async def click(self, context: interactions.Context, state: S) -> None:
        await self._function.call(self._values, context, state)

    @override
    def list_needs(self) -> list[Mapping[str, type]]:
        return [self._function.needs, *super().list_needs()]


def button[S: models.Model](
    name: str,
    label: str,
    state_type: type[S],
    *,
    style: models.ButtonStyle = models.ButtonStyle.SECONDARY,
    **settings: Unpack[hooks_lib.BaseSettings],
) -> Callable[[base.StateFunction[S]], FunctionButton[S]]:
    """Makes a button of the function below it.

    The function gets the context and the state. This does not add it
    anywhere. The `button` of a bot or a plugin does that too.

    Args:
        name: Comes back with each click. People never see it.
        label: What people read on it.
        state_type: The class of the state, such as `components.Empty`.
        style: How it looks.
        **settings: See `hooks.BaseSettings`.

    Raises:
        errors.SignatureError: Phobos could not call the function, or it
            wants another state.
    """
    look = (name, label, state_type, style)

    def make(function: base.StateFunction[S]) -> FunctionButton[S]:
        class Made(FunctionButton[S]):
            """`build` looks at the class, so each one has its own."""

            name, label, state_type, style = look

        return Made(function, settings)

    return make
