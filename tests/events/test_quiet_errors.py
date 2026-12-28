"""An error goes to the log, so it never shows what people wrote."""

import pytest

from phobos import errors
from phobos import events
from phobos import gateway
from phobos import listeners
from phobos import models
from phobos import permissions
from phobos import restful

TEXT = "my password is hunter2"
ADA = models.User(id=models.Snowflake(5), username="ada")
EVENT = events.MessageCreate(
    id=models.Snowflake(1),
    channel_id=models.Snowflake(2),
    author=ADA,
    content=TEXT,
)
CHANNEL = models.Channel(
    id=models.Snowflake(2), type=models.ChannelType.GUILD_TEXT
)


async def make_role(color: object) -> None:
    async with restful.RESTClient("fake-token", url="http://x.test") as rest:
        await rest.create_guild_role(1, color=color)


async def purge(most: object) -> None:
    async with restful.RESTClient("fake-token", url="http://x.test") as rest:
        await models.connect(CHANNEL, rest).purge(most)


async def set_permissions(target: object) -> None:
    async with restful.RESTClient("fake-token", url="http://x.test") as rest:
        channel = models.connect(CHANNEL, rest)
        await channel.set_permissions(target, allow=permissions.Permissions(8))


async def show(presence: object) -> None:
    client = gateway.GatewayClient("fake-token", intents=0)
    await client.update_presence(presence)


async def wait_for(event: object) -> None:
    await listeners.Dispatcher().wait_for(event, seconds=1)


async def wait_with(check: object) -> None:
    await listeners.Dispatcher().wait_for(
        events.MessageCreate, check, seconds=1
    )


async def hear_with(function: object) -> None:
    listeners.Dispatcher().listen(events.MessageCreate)(function)


@pytest.mark.parametrize(
    ("call", "advice"),
    [
        (make_role, "color= needs a number such as 0xE74C3C, up to 0xFFFFFF"),
        (purge, "purge needs a number of messages to look at, such as 100"),
        (set_permissions, "An ID must be a number"),
        (show, "A presence is what gateway.playing(...) returns"),
        (wait_for, "Use one, such as events.MessageCreate."),
        (wait_with, "it must be a function"),
        (hear_with, "is not a function. Write it with async def."),
    ],
)
@pytest.mark.parametrize("value", [EVENT, TEXT], ids=["event", "text"])
async def test_what_somebody_wrote_is_not_in_the_error(
    call, advice, value
) -> None:
    with pytest.raises((errors.PhobosError, ValueError)) as caught:
        await call(value)

    assert advice in str(caught.value)
    assert TEXT not in str(caught.value)
