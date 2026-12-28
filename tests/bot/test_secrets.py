"""Nothing private reaches the log, also not at the level DEBUG."""

from collections.abc import Callable
from typing import Any

import pytest

from bot import bot_room
from bot import stories
import fake_discord
from fake_discord import rest as fake_rest
from models import variables
from phobos import bot
from phobos import components
from phobos import errors
from phobos import gateway
from phobos import intents
from phobos import interactions
from phobos import restful
from phobos import sharding

SECRET = "s3cret"
"""It is in everything that a person or a bot writes here."""

WRONG: Any = [1]
"""No check, and no list of shards."""

NOTHING = intents.Intents(0)

MISTAKES: dict[str, Callable[[], object]] = {
    "bot-line-break": lambda: bot.Bot(f"{SECRET}\n"),
    "bot-bytes": lambda: bot.Bot(SECRET.encode()),
    "bot-check": lambda: bot.Bot(SECRET, checks=WRONG),
    "bot-prefix": lambda: bot.Bot(SECRET, prefix=""),
    "bot-intents": lambda: bot.Bot(SECRET, intents=WRONG),
    "bot-presence": lambda: bot.Bot(SECRET, presence=WRONG),
    "bot-run": lambda: bot.Bot("another").run(SECRET),
    "bot-environment": bot.Bot,
    "gateway-line-break": lambda: gateway.GatewayClient(
        f"{SECRET}\n", intents=NOTHING
    ),
    "gateway-bytes": lambda: gateway.GatewayClient(
        SECRET.encode(), intents=NOTHING
    ),
    "gateway-shard": lambda: gateway.GatewayClient(
        SECRET, intents=NOTHING, shard=(3, 2)
    ),
    "gateway-url": lambda: gateway.GatewayClient(
        SECRET, intents=NOTHING, url="https://discord.com"
    ),
    "shards-line-break": lambda: sharding.ShardedGateway(
        f"{SECRET}\n", intents=NOTHING, count=1
    ),
    "shards-bytes": lambda: sharding.ShardedGateway(
        SECRET.encode(), intents=NOTHING, count=1
    ),
    "shards-count": lambda: sharding.ShardedGateway(
        SECRET, intents=NOTHING, count=0
    ),
    "rest-line-break": lambda: restful.RESTClient(f"{SECRET}\n"),
    "rest-bytes": lambda: restful.RESTClient(SECRET.encode()),
    "webhook-bytes": lambda: restful.WebhookClient(
        f"https://discord.com/api/webhooks/1/{SECRET}".encode()
    ),
    "webhook-url": lambda: restful.WebhookClient(
        f"https://discord.com/api/webhooks/1/{SECRET}/slack"
    ),
}
"""What goes wrong while a program starts, with a real token in it."""


class Diary(components.Form[components.Empty]):
    """Fails after somebody has entered something private."""

    name = "diary"
    title = "Dear diary"
    state_type = components.Empty
    text = components.TextField("What happened?")

    async def submit(
        self, context: interactions.Context, state: components.Empty
    ) -> None:
        raise LookupError("no such page")


def make_bot(room: bot_room.Room) -> bot.Bot:
    """Returns a bot that repeats, fails and asks for private things."""
    app = room.make_bot(prefix="!")
    app.add_component(Diary())

    @app.command()
    async def repeat(
        context: interactions.Context, text: str, count: int = 1
    ) -> None:
        """Repeat a text."""
        await context.respond(text * count)

    @app.command()
    async def fail(context: interactions.Context, text: str) -> None:
        """Fail."""
        raise LookupError("no such row")

    async def write(context: interactions.Context) -> None:
        await context.open_form(Diary.build(components.Empty()))

    app.command("write", "Write into the diary")(write)
    return app


async def use_with_every_accident(room, app) -> None:
    """Makes calls that are slowed down, refused, lost and repeated."""
    api = room.api
    api.accidents.append(
        fake_rest.Accident(refused=fake_rest.too_fast(0.05, "shared"))
    )
    await app.rest.send_message(5, SECRET)
    api.fail_next(502)
    await app.rest.send_message(5, SECRET)
    api.refuse_next(400, 50035, "Invalid Form Body")
    with pytest.raises(errors.HTTPError):
        await app.rest.send_message(5, SECRET)
    api.garble_next()
    await app.rest.request("GET", f"/webhooks/8/{fake_rest.WEBHOOK_TOKEN}")
    async with restful.WebhookClient(api.webhook_url) as hook:
        sent = await hook.send(SECRET)
        await hook.edit_message(sent.id, SECRET + SECRET)
        await hook.get_message(sent.id)
        await hook.modify_webhook(name=SECRET)
        await hook.delete_message(sent.id)
        for prepare in (api.drop_next, api.garble_next):
            prepare()
            with pytest.raises(errors.UnreachableError):
                await hook.send(SECRET)


async def test_the_log_shows_no_token_and_no_text_of_a_person(
    room, monkeypatch
) -> None:
    monkeypatch.setattr("phobos.restful.transport.PAUSES", (0.01,) * 3)
    app = make_bot(room)
    ada = fake_discord.FakePerson(room.api, name=f"{SECRET}-ada")
    send = room.discord.send

    with stories.telling("DEBUG") as story:
        async with room.running(app):
            await fake_discord.until(room.uploads)
            await room.do(ada.use("repeat", text=SECRET))
            await room.do(ada.use("fail", text=SECRET))
            await room.do(ada.use("write"))
            await room.do(ada.fill(text=SECRET))
            for text in ("", "!repeat ", "!repeat x ", "!fail "):
                await send("MESSAGE_CREATE", ada.write(text + SECRET))
            await send("MESSAGE_CREATE", {"id": SECRET, "content": SECRET})
            await send("SOMETHING_NEW", {"content": SECRET})
            for name in ("repeat", "fail"):
                await fake_discord.until(
                    lambda name=name: story.text.count(f"/{name} took") == 2
                )
            await use_with_every_accident(room, app)
            await room.discord.connection.close(4000)
            await fake_discord.until(lambda: "is back" in story.text)
            await room.do(ada.use("repeat", text=SECRET))

    room.discord.refusal = 4004
    with (
        stories.telling("DEBUG") as refused,
        pytest.raises(errors.GatewayClosedError),
    ):
        await make_bot(room).start()

    # All of it has really happened.
    for trace in (
        "/fail failed",
        "The form 'diary' failed",
        "Skipped the event MESSAGE_CREATE",
        "The event SOMETHING_NEW came",
        "too many calls",
        "GET /webhooks/8/***: the connection to Discord failed",
        "POST /webhooks/77/***",
        "PATCH /webhooks/77/***/messages/",
        "PATCH /webhooks/77/***: 200",
        "DELETE /webhooks/77/***/messages/",
    ):
        assert trace in story.text, trace
    for private in (
        SECRET,
        bot_room.TOKEN,
        fake_rest.WEBHOOK_TOKEN,
        *ada.tokens,
    ):
        assert private not in story.text + refused.text, private


@pytest.mark.parametrize("name", MISTAKES)
def test_a_mistake_at_the_start_leaves_no_token_in_a_variable(
    name, monkeypatch
) -> None:
    monkeypatch.setenv("DISCORD_TOKEN", f"{SECRET}\n")
    # Some log tools print the variables of each function that failed.
    with pytest.raises((ValueError, errors.PhobosError)) as caught:
        MISTAKES[name]()

    shown = variables.show(caught.value)
    assert "self" in shown
    assert SECRET not in shown
