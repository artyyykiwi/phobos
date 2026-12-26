"""The example for HTTP runs, against a small Discord on this computer."""

import functools
import os
import pathlib
import re
import subprocess
import sys

from aiohttp import web
from examples import endpoint_alone
import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import restful

EXAMPLE = pathlib.Path(__file__).parent.parent / "examples/endpoint_alone.py"


async def test_a_command_works_without_a_gateway(monkeypatch, caplog):
    discord = fake_discord.FakeSender()
    async with fake_discord.FakeREST() as api:
        monkeypatch.setenv("DISCORD_TOKEN", fake_rest.TOKEN)
        monkeypatch.setenv("DISCORD_PUBLIC_KEY", discord.public_key)
        monkeypatch.setattr(
            restful,
            "RESTClient",
            functools.partial(restful.RESTClient, url=api.url),
        )
        runner = web.AppRunner(endpoint_alone.build(9), access_log=None)
        await runner.setup()
        try:
            await web.TCPSite(runner, "127.0.0.1", 0).start()
            url = f"http://127.0.0.1:{runner.addresses[0][1]}/"
            assert await discord.accepts(url)

            ada = fake_discord.FakePerson(api)
            api.lag_next(0.2)
            reply = await discord.send(url, ada.use("roll", sides=2))
            assert not api.answers
        finally:
            # The command still works, and this waits for it.
            await runner.cleanup()

    assert not caplog.messages
    assert (reply.status, reply.body) == (202, b"")
    assert re.fullmatch("You rolled [12]", ada.answer["message"]["content"])


@pytest.mark.parametrize(
    ("arguments", "variables", "code", "text"),
    [
        (["9"], {}, 1, "Check DISCORD_TOKEN"),
        (["9"], {"DISCORD_TOKEN": "x"}, 1, "not the public key"),
        ([], {}, 2, "application"),
    ],
)
def test_what_is_missing_is_explained_at_once(
    arguments, variables, code, text
):
    names = {"DISCORD_TOKEN", "DISCORD_PUBLIC_KEY"}
    environment = {k: v for k, v in os.environ.items() if k not in names}
    result = subprocess.run(
        [sys.executable, EXAMPLE, *arguments],
        env=environment | variables,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == code
    assert text in result.stderr
