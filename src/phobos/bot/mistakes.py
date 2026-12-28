"""What goes wrong most often in the first lines of a bot."""

import asyncio
import os
from typing import Final

from phobos import cache as cache_lib
from phobos import errors
from phobos import models

_VARIABLE: Final = "DISCORD_TOKEN"

TOKEN_IN_RUN: Final = (
    "app.run() takes the function that prepares the bot, but this is a text. "
    "If it is the token, write it into bot.Bot(token), or write bot.Bot() "
    f"and set the environment variable {_VARIABLE}."
)
"""It never says which text."""


def read_token() -> models.Secret:
    """Returns the token from the environment.

    Raises:
        ValueError: There is none.
    """
    # It never is in a variable as plain text, because some tools print
    # the variables of a function that failed.
    if not os.environ.get(_VARIABLE):
        raise ValueError(
            "The bot has no token. Set the environment variable "
            f"{_VARIABLE}, or write bot.Bot(token). Phobos reads no file, "
            "but uv can: uv run --env-file .env bot.py"
        )
    return models.Secret(os.environ[_VARIABLE])


def is_text(value: object) -> bool:
    """Whether somebody wrote a text where a function belongs."""
    return isinstance(value, str | models.Secret)


def check_class(kind: type) -> None:
    """Refuses settings in a class, because `Bot` would ignore them.

    A plugin and a group read them there. So a bot that should be only
    for its owner would be open for everybody.

    Raises:
        errors.CommandError: There is one.
    """
    for setting in ("checks", "hooks"):
        if hasattr(kind, setting):
            raise errors.CommandError(
                f"{kind.__name__}: a bot does not read {setting} from its "
                f"class. Pass them on with super().__init__(token, {setting}="
                "[...])."
            )
    for setting in ("ephemeral", "needs", "guild_only", "nsfw"):
        if hasattr(kind, setting):
            raise errors.CommandError(
                f"{kind.__name__}: a bot has no {setting}, so it would "
                "change nothing. Write it into each command."
            )


def check_cache(cache: object) -> None:
    """Refuses what is no cache, such as `True` or the class.

    Raises:
        ValueError: The text says what to write.
    """
    if not isinstance(cache, cache_lib.Cache):
        raise ValueError(
            "The cache of a bot must be an object, such as "
            f"bot.Bot(cache=cache.Cache(members=True)), but it is {cache!r}."
        )


def check_loop() -> None:
    """Refuses `run` in code that already runs inside `asyncio`.

    Raises:
        errors.StartError: It does.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return
    raise errors.StartError(
        [
            "app.run() starts an event loop, but one runs already. Write "
            "`await app.start()` instead."
        ]
    )
