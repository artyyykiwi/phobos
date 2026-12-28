"""Mutes people, and keeps a log of deleted and changed messages.

First turn on the Message Content Intent in Discord's developer portal,
on the page of your bot. In your server, the bot needs the permissions
Timeout Members and Manage Channels. Put its token into DISCORD_TOKEN,
run this file, and use `/modlog` once.

The log also shows messages from channels that not everybody can read.
So let only moderators into its channel, and tell the people in your
server that there is a log.
"""

import datetime
from typing import Annotated

from phobos import bot
from phobos import cache
from phobos import commands
from phobos import events
from phobos import hooks
from phobos import intents
from phobos import layouts
from phobos import markdown
from phobos import models
from phobos import permissions

LOG = "mod-log"
ADMIN = permissions.Permissions.MANAGE_GUILD
CHANNELS = permissions.Permissions.MANAGE_CHANNELS
MODERATOR = permissions.Permissions.MODERATE_MEMBERS
WRITE = (
    permissions.Permissions.VIEW_CHANNEL
    | permissions.Permissions.SEND_MESSAGES
    | permissions.Permissions.EMBED_LINKS
)

app = bot.Bot(
    # Discord never sends the text of a deleted message again. So the
    # bot can only show what it still remembers.
    cache=cache.Cache(messages=1000),
    intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT,
)


@app.command(needs=ADMIN, checks=[hooks.BotNeeds(CHANNELS)])
async def modlog(context: bot.Context) -> None:
    """Make the channel for the log."""
    guild = await context.fetch_guild()
    channel = models.find(await guild.fetch_channels(), name=LOG)
    if channel is None:
        # Nobody sees it, except the bot and the administrators.
        channel = await guild.create_channel(
            name=LOG,
            permission_overwrites=[
                models.PermissionOverwrite.for_role(guild, deny=WRITE),
                models.PermissionOverwrite.for_member(app.me, allow=WRITE),
            ],
        )
    await context.respond(
        f"The log is in {channel}. Let only moderators in.", private=True
    )


@app.command(needs=MODERATOR, checks=[hooks.BotNeeds(MODERATOR)])
async def mute(
    context: bot.Context,
    who: Annotated[models.Member, "Who should be quiet"],
    time: Annotated[
        datetime.timedelta,
        commands.duration(
            "Such as 10m, 2h or 3d", max_value=datetime.timedelta(days=28)
        ),
    ],
    why: Annotated[
        str, commands.string("For the audit log", max_length=200)
    ] = "No reason",
) -> None:
    """Stop somebody from writing and speaking for a while."""
    # Without this, a moderator could mute the people above them.
    await context.check_rank(who)
    await who.timeout(time, reason=f"{context.user.username}: {why}")
    end = markdown.time(time, "relative")
    await context.respond(f"{who} is quiet. It ends {end}.", private=True)


@app.listen()
async def note_deleted(event: events.MessageDelete) -> None:
    """Writes into the log what is gone."""
    old = app.cache.before(event)
    if old is not None:
        await write_down("Deleted", old, old.content)


@app.listen()
async def note_changed(event: events.MessageUpdate) -> None:
    """Writes into the log how a message was before."""
    old = app.cache.before(event)
    # The event also comes when only a preview of a link is new.
    if old is not None and old.content != event.content:
        await write_down("Changed. It was", old, old.content)


async def write_down(title: str, message: models.Message, text: str) -> None:
    """Sends a card about a message into the log, if there is one."""
    guild = app.cache.guilds.get(message.guild_id or 0)
    channel = models.find(guild.channels, name=LOG) if guild else None
    if channel is None or message.author.bot:
        return
    card = layouts.Embed(
        title,
        markdown.escape(text)[:4000] or "A message without text",
        fields=[
            layouts.Field("Who", f"{message.author}", inline=True),
            layouts.Field("Where", f"<#{message.channel_id}>", inline=True),
        ],
        footer=message.author.username,
    )
    await channel.send(embeds=[card])


app.run()
