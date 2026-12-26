"""Commands as classes or functions, for `/name` and `!name`.

Every style ends in `CommandRegistry.add`.
"""

from phobos.commands.base import AnyCommand
from phobos.commands.base import RunnableCommand
from phobos.commands.classes import Command
from phobos.commands.classes import Suggestions
from phobos.commands.clicks import ClickFunction
from phobos.commands.clicks import FunctionMessageCommand
from phobos.commands.clicks import FunctionUserCommand
from phobos.commands.clicks import MessageCommand
from phobos.commands.clicks import UserCommand
from phobos.commands.clicks import message_command
from phobos.commands.clicks import user_command
from phobos.commands.finding import FoundCommand
from phobos.commands.finding import FoundGroup
from phobos.commands.functions import CommandFunction
from phobos.commands.functions import CommandSettings
from phobos.commands.functions import FunctionCommand
from phobos.commands.functions import SuggestFunction
from phobos.commands.functions import command
from phobos.commands.groups import CommandHolder
from phobos.commands.groups import Group
from phobos.commands.registry import CommandRegistry
from phobos.hooks import BaseSettings
from phobos.hooks import Cooldown
from phobos.hooks import ErrorFunction
from phobos.hooks import guild_only
from phobos.options import ChannelId
from phobos.options import RoleId
from phobos.options import UserId
from phobos.options import attachment
from phobos.options import boolean
from phobos.options import channel
from phobos.options import integer
from phobos.options import member
from phobos.options import number
from phobos.options import role
from phobos.options import string
from phobos.options import user

__all__ = [
    "AnyCommand",
    "BaseSettings",
    "ChannelId",
    "ClickFunction",
    "Command",
    "CommandFunction",
    "CommandHolder",
    "CommandRegistry",
    "CommandSettings",
    "Cooldown",
    "ErrorFunction",
    "FoundCommand",
    "FoundGroup",
    "FunctionCommand",
    "FunctionMessageCommand",
    "FunctionUserCommand",
    "Group",
    "MessageCommand",
    "RoleId",
    "RunnableCommand",
    "SuggestFunction",
    "Suggestions",
    "UserCommand",
    "UserId",
    "attachment",
    "boolean",
    "channel",
    "command",
    "guild_only",
    "integer",
    "member",
    "message_command",
    "number",
    "role",
    "string",
    "user",
    "user_command",
]
