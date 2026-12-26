"""What people do with commands, buttons and forms."""

from collections.abc import Iterable, Iterator, Mapping
from typing import Any

from phobos.models import base
from phobos.models import channels as channels_lib
from phobos.models import commands
from phobos.models import enums
from phobos.models import guilds
from phobos.models import messages as messages_lib
from phobos.models import snowflakes
from phobos.models import users as users_lib


class InteractionType(enums.OpenEnum):
    """What someone did."""

    PING = 1
    """Nothing. Discord looks whether a web server is there."""

    APPLICATION_COMMAND = 2
    MESSAGE_COMPONENT = 3
    """They clicked a button, or picked from a menu."""

    APPLICATION_COMMAND_AUTOCOMPLETE = 4
    """They type, and want suggestions."""

    MODAL_SUBMIT = 5
    """They sent a form."""


class CommandInput(base.Model, frozen=True, kw_only=True):
    """One option of a command, as someone filled it in."""

    name: str
    type: commands.OptionType
    value: Any = None
    """Text, a number, or yes or no. A person or a file is an ID."""

    options: tuple["CommandInput", ...] = ()
    """What is inside, if this is a group or one of its commands."""

    focused: bool = False
    """Whether the person types here at this moment."""


class FormPart(base.Model, frozen=True, kw_only=True):
    """A part of a form that someone sent."""

    type: int = 0
    custom_id: str = ""
    """The name of the field. A part around a field has none."""

    value: Any = None
    """What the person wrote, or yes or no for a checkbox."""

    values: tuple[str, ...] = ()
    """What the person picked, if this is a list."""

    component: "FormPart | None" = None
    components: tuple["FormPart", ...] = ()


class Resolved(base.Model, frozen=True, kw_only=True):
    """The objects behind the IDs that someone picked."""

    users: Mapping[snowflakes.Snowflake, users_lib.User] = {}
    members: Mapping[snowflakes.Snowflake, users_lib.Member] = {}
    """Without `user`, because that is in `users`."""

    roles: Mapping[snowflakes.Snowflake, guilds.Role] = {}
    channels: Mapping[snowflakes.Snowflake, channels_lib.Channel] = {}
    messages: Mapping[snowflakes.Snowflake, messages_lib.Message] = {}
    attachments: Mapping[snowflakes.Snowflake, messages_lib.Attachment] = {}


class InteractionData(base.Model, frozen=True, kw_only=True):
    """What someone used, and what they entered.

    Each kind of interaction fills only some of the fields.
    """

    name: str = ""
    """The command. For a group, `path` has the whole name."""

    type: commands.CommandType = commands.CommandType.CHAT_INPUT
    options: tuple[CommandInput, ...] = ()
    target_id: snowflakes.Snowflake | None = None
    """The person or the message under a right click."""

    custom_id: str = ""
    """The button, the menu or the form."""

    values: tuple[str, ...] = ()
    """What someone picked from a menu."""

    components: tuple[FormPart, ...] = ()
    resolved: Resolved = Resolved()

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
