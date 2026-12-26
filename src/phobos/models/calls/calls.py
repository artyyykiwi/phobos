"""Everything that models ask of Discord, in one place."""

from typing import Protocol

from phobos.models.calls import channels
from phobos.models.calls import expressions
from phobos.models.calls import guilds
from phobos.models.calls import messages
from phobos.models.calls import people


class ModelCalls(
    channels.ChannelCalls,
    expressions.ExpressionCalls,
    guilds.GuildCalls,
    messages.MessageCalls,
    people.PeopleCalls,
    Protocol,
):
    """The calls behind the methods of models.

    `restful.RESTClient` has them all, and `testing` has a class that
    only writes them down. Each method lists only what must be there.
    The options are those of `RESTClient`.
    """
