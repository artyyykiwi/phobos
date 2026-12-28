"""The film night. The pages show it from line 3 on."""

import datetime
from typing import Annotated

from phobos import errors
from phobos import events
from phobos import hooks
from phobos import layouts
from phobos import markdown
from phobos import models
from phobos import permissions
from phobos import plugins
from phobos import shared

import storage

ROLE = "Film night"
CHANNEL = "film-night"
POPCORN = "\N{POPCORN}"
MODERATOR = permissions.Permissions.MANAGE_GUILD

plugin = plugins.Plugin("night")


@plugin.command(needs=MODERATOR)
async def setup(context: plugins.Context) -> None:
    """Make the role and the channel for the film night."""
    guild = await context.fetch_guild()
    role = models.find(guild.roles, name=ROLE)
    if role is None:
        role = await guild.create_role(
            name=ROLE,
            permissions=permissions.Permissions(0),
            mentionable=True,
        )
    channel = models.find(await guild.fetch_channels(), name=CHANNEL)
    if channel is None:
        channel = await guild.create_channel(
            name=CHANNEL, topic="Which film, when, and who brings snacks"
        )
    await context.respond(f"{role} and {channel} are ready.", private=True)


@plugin.command()
async def notify(context: plugins.Context) -> None:
    """Get a ping for each film night, or stop it."""
    member = context.member
    if member is None:
        raise errors.CheckFailedError("This only works in a server.")
    guild = await member.fetch_guild()
    role = models.find(guild.roles, name=ROLE)
    if role is None:
        raise errors.CheckFailedError("Somebody has to use /setup first.")
    if member.has_role(role):
        await member.remove_role(role)
        await context.respond("You get no pings any more.", private=True)
    else:
        await member.add_role(role)
        await context.respond("You get a ping from now on.", private=True)


@plugin.command(needs=MODERATOR)
async def announce(
    context: plugins.Context,
    films: shared.Shared[storage.Films],
    wait: Annotated[datetime.timedelta, "Time until the start, such as 3h"],
) -> None:
    """Announce the film with the most votes."""
    found = films.search()
    if not found:
        raise errors.CheckFailedError("There is no film yet.")
    guild = await context.fetch_guild()
    role = models.find(guild.roles, name=ROLE)
    channel = models.find(await guild.fetch_channels(), name=CHANNEL)
    if role is None or channel is None:
        raise errors.CheckFailedError("Use /setup first.")
    start = markdown.time(wait, "full")
    message = await channel.send(
        f"{role} We watch **{found[0].title}** on {start}. "
        "React with popcorn if you come.",
        mentions=layouts.Mentions(roles=[role.id]),
    )
    await message.react(POPCORN)
    await context.respond(f"It is in {channel}.", private=True)


@plugin.command(checks=[hooks.Cooldown(3, seconds=600)])
async def invite(
    context: plugins.Context,
    friend: Annotated[models.Member, "Who should come"],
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
    guild = await event.fetch_guild()
    channel = models.find(await guild.fetch_channels(), name=CHANNEL)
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
    if event.emoji != POPCORN:
        return
    channel = await event.fetch_channel()
    if channel.name != CHANNEL:
        return
    guild = await member.fetch_guild()
    role = models.find(guild.roles, name=ROLE)
    if role is not None:
        await member.add_role(role)
