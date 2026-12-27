"""Starts the bot of the tutorial. The pages show it from line 3 on."""

import datetime
from typing import Annotated
import zoneinfo

from phobos import bot
from phobos import commands
from phobos import errors
from phobos import events
from phobos import intents
from phobos import interactions
from phobos import models
from phobos import settings

import storage


class Reminder(models.Model, frozen=True, kw_only=True):
    """When and where the bot reminds people of the film night."""

    channel: models.Snowflake
    weekday: int = 5
    hour: int = 18
    zone: str = "UTC"


class Config(models.Model, frozen=True, kw_only=True):
    """What is in `bot.toml`."""

    token: models.Secret
    database: str = "films.db"
    reminder: Reminder


config = settings.load("bot.toml", Config)
zone = zoneinfo.ZoneInfo(config.reminder.zone)
films = storage.Films(config.database)

app = bot.Bot(
    config.token,
    intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS,
)
app.share(storage.Films, films)


@app.daily(datetime.time(config.reminder.hour, tzinfo=zone))
async def remind() -> None:
    """Names the favourite film on the day of the film night."""
    today = datetime.datetime.now(zone).isoweekday()
    favourites = films.search()
    if today == config.reminder.weekday and favourites:
        await app.rest.send_message(
            config.reminder.channel,
            f"Film night is today. The favourite: {favourites[0].title}",
        )


@app.listen()
async def greet(event: events.MessageCreate) -> None:
    """Answers a person who mentions the bot."""
    if not event.author.bot and app.me in event.mentions:
        await event.respond("Pong!")


@app.command()
async def ping(context: interactions.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


async def is_owner(context: interactions.Context) -> None:
    """Refuses everybody who does not own the bot."""
    application = await app.rest.get_current_application()
    if context.user.id != application.owner_id:
        raise errors.CheckFailedError("Only the owner of the bot may do this.")


@app.command(checks=[is_owner], ephemeral=True)
async def reload(
    context: interactions.Context,
    plugin: Annotated[
        str, commands.string("Which one", choices=("films", "night"))
    ],
) -> None:
    """Read the file of a plugin again."""
    try:
        await app.plugins.reload(plugin)
    except errors.PluginError as error:
        await context.respond(str(error))
    else:
        await context.respond(f"The new version of {plugin} runs.")


app.run(lambda: app.plugins.load_folder("features"))
