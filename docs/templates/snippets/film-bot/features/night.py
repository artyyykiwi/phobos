"""The film night. The pages show it from line 3 on."""

import datetime
from typing import Annotated

from phobos import commands
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import plugins
from phobos import shared

import storage

ROLE = "Film night"
CHANNEL = "film-night"
POPCORN = "\N{POPCORN}"

plugin = plugins.Plugin("night")
is_moderator = hooks.Needs(permissions.Permissions.MANAGE_GUILD)


async def find_role(guild: models.Guild) -> models.Role | None:
    """Returns the role for the film night, if it is there."""
    for role in await guild.fetch_roles():
        if role.name == ROLE:
            return role
    return None


async def find_channel(guild: models.Guild) -> models.Channel | None:
    """Returns the channel for the film night, if it is there."""
    for channel in await guild.fetch_channels():
        if channel.name == CHANNEL:
            return channel
    return None


@plugin.command(checks=[is_moderator])
async def setup(context: interactions.Context) -> None:
    """Make the role and the channel for the film night."""
    guild = await context.fetch_guild()
    role = await find_role(guild)
    if role is None:
        role = await guild.create_role(
            name=ROLE,
            permissions=permissions.Permissions(0),
            mentionable=True,
        )
    channel = await find_channel(guild)
    if channel is None:
        channel = await guild.create_channel(
            name=CHANNEL, topic="Which film, when, and who brings snacks"
        )
    await context.respond(
        f"{role.mention} and {channel.mention} are ready.", private=True
    )


@plugin.command()
async def notify(context: interactions.Context) -> None:
    """Get a ping for each film night, or stop it."""
    member = context.member
    if member is None:
        raise errors.CheckFailedError("This only works in a server.")
    role = await find_role(await member.fetch_guild())
    if role is None:
        raise errors.CheckFailedError("Somebody has to use /setup first.")
    if role.id in member.roles:
        await member.remove_role(role)
        await context.respond("You get no pings any more.", private=True)
    else:
        await member.add_role(role)
        await context.respond("You get a ping from now on.", private=True)


@plugin.command(checks=[is_moderator])
async def announce(
    context: interactions.Context,
    films: shared.Shared[storage.Films],
    hours: Annotated[
        int,
        commands.integer("In how many hours", min_value=1, max_value=168),
    ],
) -> None:
    """Announce the film with the most votes."""
    found = films.search()
    if not found:
        raise errors.CheckFailedError("There is no film yet.")
    guild = await context.fetch_guild()
    role = await find_role(guild)
    channel = await find_channel(guild)
    if role is None or channel is None:
        raise errors.CheckFailedError("Use /setup first.")
    start = datetime.datetime.now(datetime.UTC)
    start += datetime.timedelta(hours=hours)
    text = (
        f"{role.mention} We watch **{found[0].title}** on "
        f"<t:{int(start.timestamp())}:F>. React with popcorn if you come."
    )
    mentions = layouts.Mentions(roles=[role.id])
    message = await channel.send(
        layouts.Message(content=text, mentions=mentions)
    )
    await message.react(POPCORN)
    await context.respond(f"It is in {channel.mention}.", private=True)


@plugin.command(checks=[hooks.Cooldown(3, seconds=600)])
async def invite(
    context: interactions.Context,
    friend: Annotated[models.Member, commands.member("Who should come")],
) -> None:
    """Ask somebody to come to the film night."""
    text = f"{context.user.display_name} wants to watch a film with you."
    try:
        await friend.send(text)
    except errors.ForbiddenError:
        await context.respond(
            f"{friend.display_name} takes no messages.", private=True
        )
    else:
        await context.respond(
            f"I have asked {friend.display_name}.", private=True
        )


@plugin.listen()
async def welcome(event: events.GuildMemberAdd) -> None:
    """Greets a new member in the channel for the film night."""
    channel = await find_channel(await event.fetch_guild())
    if channel is not None:
        await channel.send(
            f"Welcome, {event.mention}! `/films` shows what we watch next."
        )


@plugin.listen()
async def count_in(event: events.MessageReactionAdd) -> None:
    """Gives the role to everybody who reacts with popcorn."""
    member = event.member
    if member is None or member.user is None or member.user.bot:
        return
    if event.emoji.name != POPCORN:
        return
    channel = await event.fetch_channel()
    if channel.name != CHANNEL:
        return
    role = await find_role(await member.fetch_guild())
    if role is not None:
        await member.add_role(role)
