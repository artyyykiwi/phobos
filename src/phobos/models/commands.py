"""Commands, in the form that Discord wants to receive."""

from phobos.models import base
from phobos.models import enums


class CommandType(enums.OpenEnum):
    """How people reach a command."""

    CHAT_INPUT = 1
    """They write a slash."""

    USER = 2
    """They click on a person with the right button."""

    MESSAGE = 3
    """They click on a message with the right button."""

    PRIMARY_ENTRY_POINT = 4


class OptionType(enums.OpenEnum):
    """What people can enter for an option."""

    SUB_COMMAND = 1
    SUB_COMMAND_GROUP = 2
    STRING = 3
    INTEGER = 4
    BOOLEAN = 5
    USER = 6
    CHANNEL = 7
    ROLE = 8
    MENTIONABLE = 9
    NUMBER = 10
    ATTACHMENT = 11


class CommandChoice[T: str | int | float](
    base.Model, frozen=True, kw_only=True
):
    """One of the values that people can pick."""

    name: str
    """What people see."""

    value: T
    """What the command gets."""


class CommandOption(base.Model, frozen=True, kw_only=True, omit_defaults=True):
    """One thing that a command asks for."""

    type: OptionType
    name: str
    description: str
    required: bool = False
    choices: tuple[CommandChoice[str | int | float], ...] = ()
    min_value: float | None = None
    max_value: float | None = None
    max_length: int | None = None
    autocomplete: bool = False
    """Whether the bot suggests values while someone types."""

    options: tuple["CommandOption", ...] = ()
    """What is inside, if this is a group or one of its commands."""


class ApplicationCommand(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """One command of a bot. It has a slash, or it is a right click."""

    type: CommandType
    name: str
    description: str = ""
    """Only for a slash command. A right click cannot have one."""

    options: tuple[CommandOption, ...] = ()
