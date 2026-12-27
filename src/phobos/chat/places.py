"""Looks at the channels that someone names in a chat message."""

from collections.abc import Mapping
from typing import Any

from phobos import errors
from phobos import events
from phobos import models
from phobos import options as options_lib
from phobos import permissions
from phobos.chat import contexts


async def check_channels(
    values: Mapping[str, Any],
    event: events.MessageCreate,
    rest: contexts.ChatCalls,
) -> None:
    """Refuses a channel that Discord would not offer to this person.

    For a slash command, people pick from the channels of their server.
    In chat they can write any number, also that of a hidden channel or
    of another server. The bot may be there, and it would use its own
    rights.

    Args:
        values: What the person entered, by the name of the option.
        event: The message.
        rest: What asks Discord.

    Raises:
        errors.BadValueError: The person may not name one of them. The
            text never says why, because that would tell what exists.
    """
    for name, value in values.items():
        if isinstance(value, options_lib.ChannelId) and not await _can_see(
            value, event, rest
        ):
            raise errors.BadValueError(
                f"`{name}` must be a channel of this server that you can see."
            )


async def _can_see(
    channel_id: int, event: events.MessageCreate, rest: contexts.ChatCalls
) -> bool:
    """Whether the author sees a channel, and it is in this server."""
    if event.guild_id is None:
        return False
    if channel_id == event.channel_id:
        return True  # They write there right now.
    try:
        channel = await rest.get_channel(channel_id)
        if channel.guild_id != event.guild_id:
            return False
        allowed = await rest.fetch_permissions(channel_id, event.author.id)
    except (errors.NotFoundError, errors.ForbiddenError):
        return False
    needed = permissions.Permissions.VIEW_CHANNEL
    if channel.type == models.ChannelType.PRIVATE_THREAD:
        # A thread has the permissions of the channel around it. They do
        # not say who has an invitation, only who needs none.
        needed |= permissions.Permissions.MANAGE_THREADS
    return allowed.allows(needed)
