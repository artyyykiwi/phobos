"""Starts the bot.

Put the token of a bot into DISCORD_TOKEN, and run this in the folder
above: `python -m my_bot`. Then use `/report` in a server.

The bot reads chat messages. So first turn on the Message Content Intent
in Discord's developer portal, on the page of your bot.
"""

import logging
import pathlib
from typing import Final

from phobos import bot
from phobos import intents
from phobos import models
from phobos import settings

SETTINGS: Final = pathlib.Path(__file__).with_name("bot.toml")


class Config(models.Model, frozen=True, kw_only=True):
    """What is in `bot.toml`."""

    token: models.Secret
    prefix: str = "!"


def main() -> None:
    """Loads every plugin, and runs the bot until somebody stops it."""
    config = settings.load(SETTINGS, Config)
    app = bot.Bot(
        config.token,
        intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT,
        prefix=config.prefix,
    )
    app.run(lambda: app.plugins.load_folder("my_bot.plugins"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
