"""The examples run, against a small Discord on this computer."""

import asyncio
import contextlib
import functools
import io
import os
import pathlib
import subprocess
import sys

from examples import buttons
from examples import chat_alone
from examples import parts_alone
from examples import ping
import pytest

import fake_discord
from phobos import gateway
from phobos import restful

EXAMPLES = pathlib.Path(__file__).parents[2] / "examples"


def connect(monkeypatch, discord, api) -> None:
    """Sends the clients of an example to this small Discord."""
    monkeypatch.setenv("DISCORD_TOKEN", discord.token)
    monkeypatch.setattr(
        gateway,
        "GatewayClient",
        functools.partial(gateway.GatewayClient, url=discord.url),
    )
    monkeypatch.setattr(
        restful,
        "RESTClient",
        functools.partial(restful.RESTClient, url=api.url),
    )


async def test_the_parts_work_together_without_a_bot(monkeypatch):
    printed = io.StringIO()
    monkeypatch.setattr(sys, "stdout", printed)
    async with (
        fake_discord.FakeGateway() as discord,
        fake_discord.FakeREST() as api,
    ):
        connect(monkeypatch, discord, api)
        program = asyncio.create_task(parts_alone.main())
        await discord.send("MESSAGE_CREATE", message("hello"))
        await discord.send("MESSAGE_CREATE", message("!ping"))
        await discord.send("MESSAGE_DELETE", {"id": "300", "channel_id": "5"})
        await fake_discord.until(lambda: "deleted 300" in printed.getvalue())
        program.cancel()
        await asyncio.wait([program])

    assert [call.json["content"] for call in api.calls] == ["Pong"]
    assert discord.connection.close_code == 1000


async def test_chat_commands_work_without_a_bot(monkeypatch):
    async with (
        fake_discord.FakeGateway() as discord,
        fake_discord.FakeREST() as api,
    ):
        connect(monkeypatch, discord, api)
        ada = fake_discord.FakePerson(api)
        program = asyncio.create_task(chat_alone.main())
        for text in ("!roll 1", "<@1> roll 1", "!roll 0", "hello"):
            await discord.send("MESSAGE_CREATE", ada.write(text))
        await fake_discord.until(lambda: len(api.calls) == 3)
        program.cancel()
        await asyncio.wait([program])

    assert [call.json["content"] for call in api.calls] == [
        "1",
        "1",
        "`sides` must be at least 1. Usage: `!roll [sides]`",
    ]
    assert discord.connection.close_code == 1000


async def test_the_smallest_bot_answers_ping(monkeypatch):
    async with (
        fake_discord.FakeGateway() as discord,
        fake_discord.FakeREST() as api,
    ):
        connect(monkeypatch, discord, api)
        program = asyncio.create_task(ping.main())
        await fake_discord.until(lambda: api.commands)
        raw = fake_discord.FakePerson(api).use("ping")
        await discord.send("INTERACTION_CREATE", raw)
        await fake_discord.until(lambda: raw["token"] in api.answers)
        program.cancel()
        await asyncio.wait([program])

    assert api.answers[raw["token"]]["message"]["content"] == "Pong!"
    assert discord.connection.close_code == 1000


@contextlib.asynccontextmanager
async def running_buttons(monkeypatch, api):
    """Starts the example with buttons, and stops it again."""
    async with fake_discord.FakeGateway() as discord:
        connect(monkeypatch, discord, api)
        program = asyncio.create_task(buttons.main(9))
        before = len(api.calls)
        await fake_discord.until(lambda: len(api.calls) > before)

        async def do(raw: dict) -> dict:
            """Sends what someone did, and returns the first answer."""
            await discord.send("INTERACTION_CREATE", raw)
            token = raw["token"]
            await fake_discord.until(lambda: token in api.answers)
            return api.answers[token]

        yield do
        program.cancel()
        await asyncio.wait([program])


async def test_buttons_work_without_a_bot_and_after_a_restart(monkeypatch):
    async with fake_discord.FakeREST() as api:
        ada = fake_discord.FakePerson(api)
        async with running_buttons(monkeypatch, api) as do:
            survey = (await do(ada.use("survey")))["message"]
            rules = (await do(ada.use("rules")))["message"]
        async with running_buttons(monkeypatch, api) as do:
            await do(ada.pick(survey, "Green"))
            await fake_discord.until(lambda: api.channels[0])
            await do(ada.press("Write", survey))
            sent = await do(ada.fill(text="Nice"))
            page = await do(ada.press("Next", rules))

    assert api.channels[0][0]["content"] == "You picked Green."
    assert sent["message"]["content"] == f"<@{ada.id}> wrote: Nice"
    assert page["message"]["content"] == "2. No spam."


async def test_a_slow_click_does_not_delay_the_others(monkeypatch):
    async with (
        fake_discord.FakeREST() as api,
        running_buttons(monkeypatch, api) as do,
    ):
        ada = fake_discord.FakePerson(api)
        rules = (await do(ada.use("rules")))["message"]
        api.lag_next(1)
        async with asyncio.TaskGroup() as group:
            slow = group.create_task(do(ada.press("Next", rules)))
            await fake_discord.until(lambda: not api.accidents)
            await do(ada.press("Next", rules))
            assert not slow.done()

    assert slow.result()["message"]["content"] == "2. No spam."


@pytest.mark.parametrize(
    "example",
    [
        ["chat_alone.py"],
        ["parts_alone.py"],
        ["ping.py"],
        ["buttons.py", "9"],
        ["plugins_alone.py", "9"],
    ],
    ids=" ".join,
)
def test_a_missing_token_is_explained_at_once(example):
    name, *values = example
    environment = {k: v for k, v in os.environ.items() if k != "DISCORD_TOKEN"}
    result = subprocess.run(
        [sys.executable, EXAMPLES / name, *values],
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 1
    assert "Check DISCORD_TOKEN" in result.stderr


def message(text: str) -> dict:
    author = {"id": "7", "username": "arty"}
    return {"id": "300", "channel_id": "5", "content": text, "author": author}
