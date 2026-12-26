"""The README stays true: its code runs, and its links lead somewhere."""

import asyncio
import functools
import importlib
import json
import pathlib
import random
import re
import textwrap
import tomllib
import types
from typing import Annotated

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import commands
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import interactions
from phobos import models
from phobos import restful
from phobos import testing

ROOT = pathlib.Path(__file__).parents[2]
README = ROOT.joinpath("README.md").read_text(encoding="utf-8")
# Where GitHub keeps the files of this project.
FILES = (
    r"https://(?:github\.com/artyyykiwi/phobos/blob"
    r"|raw\.githubusercontent\.com/artyyykiwi/phobos)/main/"
)
CODE = re.findall(r"^```python\n(.*?)^```$", README, re.DOTALL | re.MULTILINE)


def find_code(text: str) -> str:
    """Returns the only block of code with this text."""
    (block,) = [block for block in CODE if text in block]
    return block


def test_the_whole_bot_is_the_example() -> None:
    # `test_example_bots.py` runs this file.
    example = ROOT.joinpath("examples", "ping.py").read_text(encoding="utf-8")

    assert example.endswith(f'"""\n\n{CODE[0]}')


async def test_both_styles_make_the_same_command() -> None:
    names = {
        "Annotated": Annotated,
        "commands": commands,
        "interactions": interactions,
        "random": random,
    }
    exec(find_code("class Roll"), names)
    sent = []
    async with (
        fake_discord.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as rest,
    ):
        ada = fake_discord.FakePerson(discord)
        for command in (names["roll"], names["Roll"]()):
            registry = commands.CommandRegistry(rest)
            registry.add(command)
            sent.append(registry.payload())
            await rest.set_commands(9, registry.payload())
            raw = ada.use("roll", sides=1)
            event = events.decode(
                "INTERACTION_CREATE", json.dumps(raw).encode()
            )
            await registry.handle(event)
            answer = discord.answers[raw["token"]]["message"]
            assert answer["content"] == "You rolled 1."

    assert sent[0] == sent[1]


async def test_a_command_can_be_tested_without_discord() -> None:
    names = {
        "Annotated": Annotated,
        "commands": commands,
        "interactions": interactions,
        "random": random,
        "testing": testing,
    }
    exec(find_code("class Roll"), names)
    exec(find_code("testing.run"), names)

    await names["test_roll"]()


async def test_objects_from_discord_can_act() -> None:
    names = {"models": models}
    exec(find_code("guild.create_role"), names)
    user = {"id": "7", "username": "ada"}
    role = {"id": "50", "name": "Mods"}
    old = {"id": "3", "channel_id": "5", "author": user}
    async with (
        fake_discord.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as rest,
    ):
        discord.reply_next({"id": "20", "name": "Home"}, {"user": user}, old)
        guild = await rest.get_guild(20)
        member = await guild.fetch_member(7)
        message = await rest.get_channel_message(5, 3)
        discord.reply_next(role, None)
        await names["promote"](guild, member, message)

    created, given, replied = discord.calls[-3:]
    assert created.path == "/guilds/20/roles"
    assert created.json == {"name": "Mods", "hoist": True}
    assert given.method == "PUT"
    assert given.path == "/guilds/20/members/7/roles/50"
    assert replied.path == "/channels/5/messages"
    assert replied.json["content"] == "<@7> is a moderator now."
    assert replied.json["message_reference"]["message_id"] == "3"


async def test_the_gateway_alone_yields_events(capsys) -> None:
    names = {"events": events, "gateway": gateway}
    body = textwrap.indent(find_code("GatewayClient"), "    ")
    exec(f"async def listen(token, wanted):\n{body}", names)
    author = {"id": "7", "username": "ada"}
    raw = {"id": "3", "channel_id": "5", "content": "hi", "author": author}
    async with fake_discord.FakeGateway() as discord:
        names["gateway"] = types.SimpleNamespace(
            GatewayClient=functools.partial(
                gateway.GatewayClient, url=discord.url
            )
        )
        listening = asyncio.create_task(
            names["listen"](discord.token, intents.Intents.GUILD_MESSAGES)
        )
        await discord.send("MESSAGE_CREATE", raw)
        written = ""
        async with asyncio.timeout(5):
            while not written:
                await asyncio.sleep(0.001)
                written = capsys.readouterr().out
        listening.cancel()
        await asyncio.wait([listening])

    assert written == "ada wrote hi\n"


async def test_a_webhook_needs_only_its_url() -> None:
    names = {"restful": restful}
    body = textwrap.indent(find_code("WebhookClient"), "    ")
    exec(f"async def send(url):\n{body}", names)
    async with fake_discord.FakeREST() as discord:
        await names["send"](discord.webhook_url)

    assert discord.calls[0].json["content"] == "Build 42 passed"


@pytest.mark.parametrize("path", re.findall(rf"{FILES}([^)\"]+)", README))
def test_every_link_to_a_file_leads_somewhere(path) -> None:
    assert ROOT.joinpath(path).exists()


def test_every_link_also_works_on_pypi() -> None:
    # PyPI shows the same page, but it has none of the files.
    links = re.findall(r'(?:\]\(|(?:src|href)=")([^)"]+)', README)

    assert [link for link in links if not link.startswith("https://")] == []


def test_the_name_to_install_is_the_name_of_the_package() -> None:
    text = ROOT.joinpath("pyproject.toml").read_text(encoding="utf-8")
    project = tomllib.loads(text)["project"]
    installed = re.findall(r"(?:uv add|pip install) \"?([\w-]+)", README)
    extras = re.findall(r"^\| `(\w+)` \| `", README, re.MULTILINE)

    assert set(installed) == {project["name"]}
    assert set(extras) == set(project["optional-dependencies"]) - {"test"}


def test_every_example_is_in_the_list() -> None:
    listed = re.findall(
        r"^\| \[.*/examples/([\w/]+\.py)\)", README, re.MULTILINE
    )

    folder = ROOT.joinpath("examples")
    found = [*folder.glob("*.py"), *folder.glob("*/__main__.py")]
    files = {path.relative_to(folder).as_posix() for path in found}
    assert files == set(listed)


@pytest.mark.parametrize(
    "part", re.findall(r"^\| `(\w+)` \| (?!`)", README, re.MULTILINE)
)
def test_every_part_in_the_list_exists(part) -> None:
    assert importlib.import_module(f"phobos.{part}").__doc__
