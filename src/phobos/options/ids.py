"""What a command gets when someone picks a person, channel or role."""

from phobos import models


class UserId(models.Snowflake):
    """The ID of a person."""

    __slots__ = ()


class ChannelId(models.Snowflake):
    """The ID of a channel."""

    __slots__ = ()


class RoleId(models.Snowflake):
    """The ID of a role."""

    __slots__ = ()
