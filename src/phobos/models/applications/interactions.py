"""What people do with commands, buttons, menus and forms.

`events.InteractionCreate` has the whole interaction, and this file has
what is in it.
"""

from collections.abc import Iterable, Iterator
from typing import Any

from phobos.models.applications import commands
from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.components import components as components_lib
from phobos.models.messages import messages


class InteractionCallbackType(enums.OpenEnum):
    """What a bot does with an interaction."""

    PONG = 1
    """Tells Discord that the web server is there."""

    CHANNEL_MESSAGE_WITH_SOURCE = 4
    """Answers with a message."""

    DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE = 5
    """Asks for more time. People see that the bot is thinking."""

    DEFERRED_UPDATE_MESSAGE = 6
    """Asks for more time, and people see nothing.

    Only for a button, a menu or a form.
    """

    UPDATE_MESSAGE = 7
    """Changes the message with the button or the menu."""

    APPLICATION_COMMAND_AUTOCOMPLETE_RESULT = 8
    """Suggests values while someone types."""

    MODAL = 9
    """Opens a form. A form cannot open another one."""

    PREMIUM_REQUIRED = 10
    """Old. A button with the style `PREMIUM` does it better."""

    LAUNCH_ACTIVITY = 12
    """Opens the activity of the app."""

    SOCIAL_LAYER_SKU_PURCHASE_ELIGIBILITY = 13
    """Tells Discord whether someone may buy something in the game."""


# In the next two classes, `value` takes anything. If Discord invents a
# new kind of answer, the rest of the interaction must still arrive.
class CommandInput(base.Model, frozen=True, kw_only=True):
    """One option of a command, as someone filled it in."""

    name: str
    type: commands.OptionType
    value: Any = None
    """Text, a number, or yes or no.

    A person, a role, a channel or a file is an ID, as text. To find it
    in `InteractionData.resolved`, use `Snowflake(value)`.
    """

    options: tuple["CommandInput", ...] = ()
    """What is inside, if this is a group or one of its commands."""

    focused: bool = False
    """Whether the person types here at this moment."""


class FormPart(base.Model, frozen=True, kw_only=True):
    """A part of a form that someone sent."""

    type: components_lib.ComponentType | None = None
    id: int | None = None
    """The number of the part in the form."""

    custom_id: str = ""
    """The name of the field. A part around a field has none."""

    value: Any = None
    """What the person entered.

    Text for a `TextInput` or a `RadioGroup`, yes or no for a
    `Checkbox`, and a number such as `0x57F287` for a `ColorPicker`.
    None if they picked nothing, or if the field has `values`.
    """

    values: tuple[str, ...] = ()
    """What the person picked from a list, or the IDs of their files.

    To find what belongs to an ID in `InteractionData.resolved`, use
    `Snowflake(value)`.
    """

    component: "FormPart | None" = None
    """The field, if this is a `Label`."""

    components: tuple["FormPart", ...] = ()
    """The fields, if this is an old form with an `ActionRow`."""


class InteractionData(base.Model, frozen=True, kw_only=True):
    """What someone used, and what they entered.

    Each kind of interaction fills only some of the fields.
    """

    id: snowflakes.Snowflake | None = None
    """The ID of the command.

    For a button or a menu, it is only its number in the message.
    """

    name: str = ""
    """The command. For a group, `path` has the whole name."""

    type: commands.CommandType | None = None
    """What kind of command it is. None for a button or a form."""

    guild_id: snowflakes.Snowflake | None = None
    """The server that the command belongs to.

    None if the command works in every server.
    """

    version: snowflakes.Snowflake | None = None
    """The version of the command, while someone types."""

    options: tuple[CommandInput, ...] = ()
    """What people entered. `inputs` finds it in a group too.

    While someone types, required ones can be missing.
    """

    target_id: snowflakes.Snowflake | None = None
    """The person or the message under a right click."""

    custom_id: str = ""
    """The button, the menu or the form."""

    component_type: components_lib.ComponentType | None = None
    """Whether it was a button, or which kind of menu."""

    values: tuple[str, ...] = ()
    """What someone picked from a menu, always as text.

    People, roles and channels are IDs. To find them in `resolved`, use
    `Snowflake(value)`.
    """

    components: tuple[FormPart, ...] = ()
    """The parts of a form. `fields` finds one by its name."""

    resolved: messages.Resolved = messages.Resolved()

    @property
    def path(self) -> tuple[str, ...]:
        """The name of the command, after the names of its groups."""
        return (self.name, *(step.name for step in self._steps()))

    @property
    def inputs(self) -> tuple[CommandInput, ...]:
        """What people entered, also when the command is in a group."""
        steps = tuple(self._steps())
        return steps[-1].options if steps else self.options

    @property
    def fields(self) -> dict[str, FormPart]:
        """The fields of a form, by their `custom_id`."""
        return {
            part.custom_id: part
            for part in _flatten(self.components)
            if part.custom_id
        }

    def _steps(self) -> Iterator[CommandInput]:
        """Goes from the group down to the command."""
        options = self.options
        while options and options[0].type in (
            commands.OptionType.SUB_COMMAND,
            commands.OptionType.SUB_COMMAND_GROUP,
        ):
            yield options[0]
            options = options[0].options


def _flatten(parts: Iterable[FormPart]) -> Iterator[FormPart]:
    """Returns every part, however deep it is."""
    for part in parts:
        yield part
        yield from _flatten(part.components)
        if part.component is not None:
            yield from _flatten([part.component])


class InteractionCallback(unique.Unique, frozen=True, kw_only=True):
    """What became of an interaction after the bot answered."""

    type: commands.InteractionType | None = None
    activity_instance_id: str | None = None
    """The activity that someone opened or joined."""

    response_message_id: snowflakes.Snowflake | None = None
    """The message that the answer made."""

    response_message_loading: bool = False
    """Whether people see that the bot is thinking."""

    response_message_ephemeral: bool = False
    """Whether only one person can see the message."""

    channel_id: snowflakes.Snowflake | None = None
    guild_id: snowflakes.Snowflake | None = None


class InteractionCallbackActivityInstance(
    base.Model, frozen=True, kw_only=True
):
    """An activity that runs now, because the bot answered with it."""

    id: str = ""
    """This one is text, and not a number."""


class InteractionCallbackResource(base.Model, frozen=True, kw_only=True):
    """What an answer made or changed: a message or an activity."""

    type: InteractionCallbackType | None = None
    activity_instance: InteractionCallbackActivityInstance | None = None
    """Only after `LAUNCH_ACTIVITY`."""

    message: messages.Message | None = None
    """Only after an answer with a message, or a change of one."""


class InteractionCallbackResponse(base.Model, frozen=True, kw_only=True):
    """What Discord sends back when a bot answers.

    Only if the bot asked for it with `with_response`.
    """

    interaction: InteractionCallback | None = None
    resource: InteractionCallbackResource | None = None
    """None if the answer made nothing, such as a form."""
