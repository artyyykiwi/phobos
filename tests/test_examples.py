"""The examples run, against a small Discord on this computer."""

import asyncio
import functools
import io
import os
import pathlib
import subprocess
import sys

from examples import parts_alone

import fake_discord
from phobos import gateway
from phobos import restful

EXAMPLES = pathlib.Path(__file__).parent.parent / "examples"


async def test_the_parts_work_together_without_a_bot(monkeypatch):
    printed = io.StringIO()
    monkeypatch.setattr(sys, "stdout", printed)
    async with (
        fake_discord.FakeGateway() as discord,
        fake_discord.FakeREST() as api,
    ):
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
        program = asyncio.create_task(parts_alone.main())
        await discord.send("MESSAGE_CREATE", message("hello"))
        await discord.send("MESSAGE_CREATE", message("!ping"))
        await discord.send("MESSAGE_DELETE", {"id": "300", "channel_id": "5"})
        await fake_discord.until(lambda: "deleted 300" in printed.getvalue())
        program.cancel()
        await asyncio.wait([program])

    assert [call.json["content"] for call in api.calls] == ["Pong"]
    assert discord.connection.close_code == 1000


def test_a_missing_token_is_explained_at_once():
    environment = {k: v for k, v in os.environ.items() if k != "DISCORD_TOKEN"}
    result = subprocess.run(
        [sys.executable, EXAMPLES / "parts_alone.py"],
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
