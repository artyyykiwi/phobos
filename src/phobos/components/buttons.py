"""Buttons, as classes or functions."""

import abc
from collections.abc import Callable
import re
from typing import Any, Final, Unpack, overload, override

import msgspec

from phobos import errors
from phobos import events
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import models
from phobos import signatures
from phobos.components import base
from phobos.components import carrying
from phobos.components import states

_STYLES: Final = (
    models.ButtonStyle.PRIMARY,
    models.ButtonStyle.SECONDARY,
    models.ButtonStyle.SUCCESS,
    models.ButtonStyle.DANGER,
)
"""Only buttons with these tell the bot about a click."""

_CLICKED: Final = (
    models.ComponentType.BUTTON,
    models.ComponentType.MENU_ACTION_ITEM,
)
"""A line in an overflow menu can carry the `custom_id` of a button."""

_OWN_EMOJI: Final = re.compile(r"<(a?):(\w+):(\d+)>", re.ASCII)


class Button[S: models.Model](base.StatefulComponent[S]):
    """A button. `build` makes one for a message.

    A line in a `models.OverflowMenu` works too, if it has the
    `custom_id` of such a button.
    """

    type_name = "button"
    setting_advice = base.ADVICE_WITH_OWNER

    label: str = ""
    """What people read on it, up to 80 characters.

    It can be empty if there is an emoji.
    """

    style: models.ButtonStyle = models.ButtonStyle.SECONDARY

    emoji: str | models.PartialEmoji | None = None
    """Stands before the label.

    Write the emoji itself, or `<:name:id>` for one that a server or
    your app uploaded.
    """

    @abc.abstractmethod
    async def click(self, context: interactions.Context, state: S) -> None:
        """Does the work, and answers if there is something to say.

        `context.update` changes the message with the button.
        """

    @overload
    @classmethod
    def build(
        cls: "type[Button[states.Empty]]",
        state: states.Empty = ...,
        *,
        only_for: carrying.Owner = ...,
        label: str | None = None,
        disabled: bool = False,
    ) -> models.Button: ...
    @overload
    @classmethod
    def build(
        cls,
        state: S,
        *,
        only_for: carrying.Owner = ...,
        label: str | None = None,
        disabled: bool = False,
    ) -> models.Button: ...
    @classmethod
    def build(
        cls,
        state: Any = None,
        *,
        only_for: carrying.Owner = msgspec.UNSET,
        label: str | None = None,
        disabled: bool = False,
    ) -> models.Button:
        """Makes a button for a message.

        Args:
            state: What `click` gets. Leave it out if the button carries
                none.
            only_for: The only person who may click: a user, a member or
                an ID. Everybody else reads "This is not for you.", and
                no code runs. Without it, everybody who sees the button
                can click it. It takes 11 of the 100 characters that the
                name and the state have together.
            label: Another text for this one button.
            disabled: Whether it is grey, so nobody can click it.

        Raises:
            errors.PayloadTooLargeError: The state is too large.
            errors.ComponentError: A value cannot travel in it, or
                `only_for` is no person.
        """
        custom_id = carrying.pack(
            cls, state, cls.state_type, only_for=only_for
        )
        try:
            return cls._draw(custom_id, label=label, disabled=disabled)
        except ValueError as error:
            raise errors.ComponentError(
                f"The button {cls.name!r} cannot work, because {error}"
            ) from None

    @classmethod
    def _draw(
        cls,
        custom_id: str,
        *,
        label: str | None = None,
        disabled: bool = False,
    ) -> models.Button:
        """Makes the button itself.

        Raises:
            ValueError: There is nothing to see on it.
        """
        label = cls.label if label is None else label
        emoji = None if cls.emoji is None else _read_emoji(cls.emoji)
        if not label and emoji is None:
            raise ValueError(
                'it needs a label, such as "Delete", or an emoji.'
            )
        return models.Button(
            label=label or None,
            style=cls.style,
            emoji=emoji,
            custom_id=custom_id,
            disabled=disabled,
        )

    @override
    def fits(self, event: events.InteractionCreate) -> bool:
        return event.data.component_type in _CLICKED

    @override
    async def receive(
        self, context: interactions.Context, event: events.InteractionCreate
    ) -> None:
        state = carrying.unpack(self, event.data.custom_id, self.state_type)
        await self.click(context, state)

    @override
    def validate(self) -> None:
        super().validate()
        base.check_methods(self, "click", called_by="receive")
        base.check_names(
            self,
            models.Button,
            instead={
                "custom_id": "name",
                "disabled": "build(..., disabled=True)",
            },
        )
        if self.style not in _STYLES:
            raise base.mistake(
                self,
                "Discord tells the bot about a click only when the style is "
                "PRIMARY, SECONDARY, SUCCESS or DANGER. For a link, use "
                "models.Button.",
            )
        try:
            base.check_look(self, self._draw(self.name))
        except ValueError as error:
            raise base.mistake(self, str(error)) from None


class FunctionButton[S: models.Model](base.FunctionComponent[S], Button[S]):
    """A button made of a function. `components.button` makes one."""

    @override
    async def click(self, context: interactions.Context, state: S) -> None:
        await self._call_function(context, state)


@overload
def button(
    name: str,
    label: str,
    state_type: None = None,
    *,
    style: models.ButtonStyle = models.ButtonStyle.SECONDARY,
    emoji: str | models.PartialEmoji | None = None,
    **settings: Unpack[hooks_lib.BaseSettings],
) -> Callable[[base.ContextFunction], FunctionButton[states.Empty]]: ...
@overload
def button[S: models.Model](
    name: str,
    label: str,
    state_type: type[S],
    *,
    style: models.ButtonStyle = models.ButtonStyle.SECONDARY,
    emoji: str | models.PartialEmoji | None = None,
    **settings: Unpack[hooks_lib.BaseSettings],
) -> Callable[[base.StateFunction[S]], FunctionButton[S]]: ...
def button(
    name: str,
    label: str,
    state_type: type[Any] | None = None,
    *,
    style: models.ButtonStyle = models.ButtonStyle.SECONDARY,
    emoji: str | models.PartialEmoji | None = None,
    **settings: Unpack[hooks_lib.BaseSettings],
) -> Callable[[signatures.Function], FunctionButton[Any]]:
    """Makes a button of the function below it.

        @components.button("yes", "Delete")
        async def yes(context: interactions.Context) -> None: ...

    The function gets the context, and the state if there is one. This
    does not add it anywhere. The `button` of a bot or a plugin does
    that too.

    Args:
        name: Comes back with each click. People never see it.
        label: What people read on it. It can be empty if there is an
            emoji.
        state_type: The class of the state. Without it, the button
            carries none, and the function gets only the context.
        style: How it looks.
        emoji: Stands before the label. See `Button.emoji`.
        **settings: See `hooks.BaseSettings`.

    Raises:
        errors.SignatureError: Phobos could not call the function, or it
            wants another state.
    """
    state = (state_type or states.Empty, state_type is not None)
    look = (name, label, style, emoji)

    def make(function: signatures.Function) -> FunctionButton[Any]:
        class Made(FunctionButton[Any]):
            """`build` looks at the class, so each one has its own."""

            state_type, _takes_state = state
            name, label, style, emoji = look

        return Made(function, settings)

    return make


def _read_emoji(emoji: object) -> models.PartialEmoji:
    """Turns an emoji into the form that a button needs.

    Raises:
        ValueError: This is no emoji.
    """
    if isinstance(emoji, models.PartialEmoji) and (emoji.id or emoji.name):
        # An `Emoji` of a server has more fields, and Discord wants
        # none of them here.
        return models.PartialEmoji(
            id=emoji.id, name=emoji.name, animated=emoji.animated
        )
    if isinstance(emoji, str):
        if found := _OWN_EMOJI.fullmatch(emoji):
            animated, name, number = found.groups()
            return models.PartialEmoji(
                id=models.Snowflake(number), name=name, animated=bool(animated)
            )
        # Discord would refuse `:cat:` and `cat`, but only much later.
        if not emoji.isascii() and emoji.split() == [emoji]:
            return models.PartialEmoji(name=emoji)
    raise ValueError(
        f"{emoji!r} is no emoji. Write the emoji itself, or <:name:id> for "
        "one that a server or your app uploaded."
    )
