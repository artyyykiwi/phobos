"""What a command can ask for."""

from phobos.options.arranging import arrange
from phobos.options.arranging import check_name
from phobos.options.arranging import find_in_class
from phobos.options.asking import Choices
from phobos.options.asking import attachment
from phobos.options.asking import boolean
from phobos.options.asking import channel
from phobos.options.asking import choices_from
from phobos.options.asking import integer
from phobos.options.asking import member
from phobos.options.asking import number
from phobos.options.asking import role
from phobos.options.asking import string
from phobos.options.asking import user
from phobos.options.base import Option
from phobos.options.ids import ChannelId
from phobos.options.ids import RoleId
from phobos.options.ids import UserId
from phobos.options.kinds import ChoiceOption
from phobos.options.kinds import MemberOption

__all__ = [
    "ChannelId",
    "ChoiceOption",
    "Choices",
    "MemberOption",
    "Option",
    "RoleId",
    "UserId",
    "arrange",
    "attachment",
    "boolean",
    "channel",
    "check_name",
    "choices_from",
    "find_in_class",
    "integer",
    "member",
    "number",
    "role",
    "string",
    "user",
]
