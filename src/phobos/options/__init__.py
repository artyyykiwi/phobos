"""What a command can ask for."""

from phobos.options.arranging import arrange
from phobos.options.arranging import check_name
from phobos.options.arranging import find_in_class
from phobos.options.asking import Choices
from phobos.options.asking import boolean
from phobos.options.asking import choices_from
from phobos.options.asking import duration
from phobos.options.asking import integer
from phobos.options.asking import number
from phobos.options.asking import string
from phobos.options.base import Option
from phobos.options.durations import DurationOption
from phobos.options.ids import ChannelId
from phobos.options.ids import RoleId
from phobos.options.ids import UserId
from phobos.options.kinds import ChoiceOption
from phobos.options.picked import ChannelLimits
from phobos.options.picked import MemberOption
from phobos.options.picked import WholeOption
from phobos.options.picked import check_file_types
from phobos.options.picking import attachment
from phobos.options.picking import channel
from phobos.options.picking import member
from phobos.options.picking import role
from phobos.options.picking import user
from phobos.options.picking import whole_channel
from phobos.options.picking import whole_role
from phobos.options.picking import whole_user

__all__ = [
    "ChannelId",
    "ChannelLimits",
    "ChoiceOption",
    "Choices",
    "DurationOption",
    "MemberOption",
    "Option",
    "RoleId",
    "UserId",
    "WholeOption",
    "arrange",
    "attachment",
    "boolean",
    "channel",
    "check_file_types",
    "check_name",
    "choices_from",
    "duration",
    "find_in_class",
    "integer",
    "member",
    "number",
    "role",
    "string",
    "user",
    "whole_channel",
    "whole_role",
    "whole_user",
]
