"""Finds the channels, roles and people that a chat message names."""

from collections.abc import Mapping
from typing import Any, Final, TypeGuard

from phobos import errors
from phobos import events
from phobos import models
from phobos import options as options_lib
from phobos import permissions
from phobos.chat import answers

_WANTED: Final[Mapping[type, str]] = {
    options_lib.ChannelId: "a channel of this server that you can see",
    options_lib.RoleId: "a role of this server",
    options_lib.UserId: "a person",
}


async def find_things(
    options: Mapping[str, options_lib.Option[Any]],
    values: Mapping[str, Any],
    event: events.MessageCreate,
    rest: answers.ChatCalls,
) -> dict[str, Any]:
    """Puts whole objects in the place of IDs, and refuses the hidden.

    For a slash command, people pick from the channels and roles of
    their server. In chat they can write any number, also that of a
    hidden channel or of another server. The bot may be there, and it
    would use its own rights.

    Args:
        options: What the command asks for.
        values: What the person entered, by the name of the option.
        event: The message.
        rest: What asks Discord. It hears only about what must be known.

    Returns:
        What the command gets.

    Raises:
        errors.BadValueError: The person may not name one of them. The
            text never says why, because that would tell what exists.
    """
    found: dict[str, Any] = {}
    for name, value in values.items():
        if value is None:  # An option of your own can say so.
            found[name] = None
            continue
        option = options[name]
        try:
            thing = await _find(option, value, event, rest)
        except (errors.NotFoundError, errors.ForbiddenError):
            thing = None
        if thing is None:
            wanted = _WANTED[type(value)]
            raise errors.BadValueError(f"`{name}` must be {wanted}.")
        if isinstance(thing, models.Channel) and _is_limited(option):
            option.check_channel(name, thing)
        is_whole = isinstance(option, options_lib.WholeOption)
        found[name] = thing if is_whole else value
    return found


async def check_age(
    event: events.MessageCreate, rest: answers.ChatCalls
) -> None:
    """Refuses a command for adults where anybody could be.

    For a slash command, Discord takes care of that.

    Args:
        event: The message.
        rest: What asks Discord.

    Raises:
        errors.CheckFailedError: This is no age-restricted channel.
    """
    if event.guild_id is not None:
        channel = await rest.get_channel(event.channel_id)
        if channel.is_thread and channel.parent_id is not None:
            channel = await rest.get_channel(channel.parent_id)
        if channel.nsfw:
            return
    raise errors.CheckFailedError(
        "This only works in an age-restricted channel."
    )


async def _find(
    option: options_lib.Option[Any],
    value: object,
    event: events.MessageCreate,
    rest: answers.ChatCalls,
) -> object:
    """Returns the object behind an ID, or `None` if it is refused.

    A value that needs no question comes back as it is.
    """
    is_whole = isinstance(option, options_lib.WholeOption)
    if isinstance(value, options_lib.ChannelId):
        is_here = event.guild_id is not None and value == event.channel_id
        if is_here and not is_whole and not _is_limited(option):
            return value  # They write there right now, so they see it.
        return await _find_channel(value, event, rest)
    if is_whole and isinstance(value, options_lib.RoleId):
        return await _find_role(value, event, rest)
    if is_whole and isinstance(value, options_lib.UserId):
        return await _find_user(value, event, rest)
    return value


async def _find_user(
    user_id: int, event: events.MessageCreate, rest: answers.ChatCalls
) -> models.User:
    """Returns a person. For a mention, nobody has to ask."""
    for person in event.mentions:
        if person.id == user_id:
            return models.copy_as(models.User, person)
    return await rest.get_user(user_id)


async def _find_role(
    role_id: int, event: events.MessageCreate, rest: answers.ChatCalls
) -> models.Role | None:
    """Returns a role of this server, where everybody sees them all."""
    if event.guild_id is None:
        return None
    return await rest.get_guild_role(event.guild_id, role_id)


async def _find_channel(
    channel_id: int, event: events.MessageCreate, rest: answers.ChatCalls
) -> models.Channel | None:
    """Returns a channel of this server that the author sees.

    As with a slash command, it says what the author may do there.
    """
    if event.guild_id is None:
        return None
    channel = await rest.get_channel(channel_id)
    if channel.guild_id != event.guild_id:
        return None
    allowed = await rest.fetch_permissions(channel_id, event.author.id)
    needed = permissions.Permissions.VIEW_CHANNEL
    if channel.type == models.ChannelType.PRIVATE_THREAD:
        # A thread has the permissions of the channel around it. They do
        # not say who has an invitation, only who needs none.
        needed |= permissions.Permissions.MANAGE_THREADS
    if channel_id != event.channel_id and not allowed.allows(needed):
        return None
    return models.replace(channel, permissions=allowed)


def _is_limited(
    option: options_lib.Option[Any],
) -> TypeGuard[options_lib.ChannelLimits[Any]]:
    """Whether only some kinds of channels are allowed."""
    return isinstance(option, options_lib.ChannelLimits) and bool(
        option.channel_types
    )
