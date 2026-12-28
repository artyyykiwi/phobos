"""Commands as classes or functions, for `/name` and `!name`.

Every style ends in `CommandRegistry.add`.
"""

from phobos.commands.base import AnyCommand
from phobos.commands.base import AnyCommandSettings
from phobos.commands.base import RunnableCommand
from phobos.commands.classes import Command
from phobos.commands.classes import Suggestions
from phobos.commands.clicks import ClickFunction
from phobos.commands.clicks import FunctionMemberCommand
from phobos.commands.clicks import FunctionMessageCommand
from phobos.commands.clicks import FunctionUserCommand
from phobos.commands.clicks import MemberCommand
from phobos.commands.clicks import MessageCommand
from phobos.commands.clicks import UserCommand
from phobos.commands.clicks import UserCommandMaker
from phobos.commands.clicks import message_command
from phobos.commands.clicks import user_command
from phobos.commands.finding import FoundCommand
from phobos.commands.finding import FoundGroup
from phobos.commands.functions import CommandFunction
from phobos.commands.functions import CommandSettings
from phobos.commands.functions import FunctionCommand
from phobos.commands.functions import SuggestForFunction
from phobos.commands.functions import SuggestFunction
from phobos.commands.functions import command
from phobos.commands.groups import CommandHolder
from phobos.commands.groups import Group
from phobos.commands.groups import GroupSettings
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
from phobos.options import duration
from phobos.options import integer
from phobos.options import member
from phobos.options import number
from phobos.options import role
from phobos.options import string
from phobos.options import user
from phobos.options import whole_channel
from phobos.options import whole_role
from phobos.options import whole_user

__all__ = [
    "AnyCommand",
    "AnyCommandSettings",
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
    "FunctionMemberCommand",
    "FunctionMessageCommand",
    "FunctionUserCommand",
    "Group",
    "GroupSettings",
    "MemberCommand",
    "MessageCommand",
    "RoleId",
    "RunnableCommand",
    "SuggestForFunction",
    "SuggestFunction",
    "Suggestions",
    "UserCommand",
    "UserCommandMaker",
    "UserId",
    "attachment",
    "boolean",
    "channel",
    "command",
    "duration",
    "guild_only",
    "integer",
    "member",
    "message_command",
    "number",
    "role",
    "string",
    "user",
    "user_command",
    "whole_channel",
    "whole_role",
    "whole_user",
]
