"""The README stays true: its code runs, and its links lead somewhere."""

import importlib
import json
import pathlib
import random
import re
import textwrap
import tomllib
from typing import Annotated

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import commands
from phobos import events
from phobos import interactions
from phobos import restful

ROOT = pathlib.Path(__file__).parent.parent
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
    # `test_examples.py` runs this file.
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
    listed = re.findall(r"^\| \[.*/examples/(\w+\.py)\)", README, re.MULTILINE)

    files = {path.name for path in ROOT.joinpath("examples").glob("*.py")}
    assert files == set(listed)


@pytest.mark.parametrize(
    "part", re.findall(r"^\| `(\w+)` \| (?!`)", README, re.MULTILINE)
)
def test_every_part_in_the_list_exists(part) -> None:
    assert importlib.import_module(f"phobos.{part}").__doc__
