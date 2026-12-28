"""Answers `/ping`, and people who mention it. It is the smallest bot.

Put the token of a bot into DISCORD_TOKEN, and run this file. Then write
`/ping` in a server where the bot is, or mention the bot.
"""

from phobos import bot
from phobos import events

app = bot.Bot()


@app.listen()
async def greet(event: events.MessageCreate) -> None:
    """Answers a person who mentions the bot."""
    if not event.author.bot and app.me in event.mentions:
        await event.respond("Pong!")


@app.command()
async def ping(context: bot.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


app.run()
