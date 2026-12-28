"""What the tests of buttons, menus, pages and forms share."""

import json

from phobos import events
from phobos import layouts
from phobos import models

PRIVATE = 1 << 6


class Target(models.Model, frozen=True, kw_only=True):
    """The person that something is about."""

    user_id: models.Snowflake


TARGET = Target(user_id=models.Snowflake(7))


def read(raw: dict) -> events.InteractionCreate:
    """Reads an event as the gateway does."""
    event = events.decode("INTERACTION_CREATE", json.dumps(raw).encode())
    assert isinstance(event, events.InteractionCreate)
    return event


def shown(discord) -> list[tuple[str, bool]]:
    """Returns every later message, and whether it is private."""
    return [
        (one["content"], bool(one["flags"] & PRIVATE))
        for one in discord.channels[0]
    ]


async def post(discord, rest, *parts: models.Component) -> dict:
    """Sends a message with one row for each part."""
    rows = [layouts.row(part) for part in parts]
    await rest.send(5, layouts.Message(content="Hi", components=rows))
    return discord.channels[5][-1]


async def press(registry, person, label: str, message: dict) -> None:
    """Clicks a button, and waits for the bot."""
    await registry.handle(read(person.press(label, message)))


async def pick(registry, person, message: dict, *picked: object) -> None:
    """Picks from the only menu, and waits for the bot."""
    await registry.handle(read(person.pick(message, *picked)))
