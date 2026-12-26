"""The examples for HTTP run, against a small Discord on this computer."""

import asyncio
import functools
import os
import pathlib
import re
import subprocess
import sys

from aiohttp import web
from examples import endpoint_alone
from examples import webhook_events_alone
import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import events
from phobos import restful

EXAMPLES = pathlib.Path(__file__).parents[2] / "examples"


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


async def test_events_arrive_without_a_bot(monkeypatch, caplog, capsys):
    discord = fake_discord.FakeSender()
    monkeypatch.setenv("DISCORD_PUBLIC_KEY", discord.public_key)
    monkeypatch.setattr(webhook_events_alone, "purchases", {})
    runner = web.AppRunner(webhook_events_alone.build(), access_log=None)
    may_end, ended = asyncio.Event(), []

    async def forget(event: events.ApplicationDeauthorized) -> None:
        await may_end.wait()
        ended.append(event.user.id)

    remove = webhook_events_alone.dispatcher.subscribe(
        events.ApplicationDeauthorized, forget
    )
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        url = f"http://127.0.0.1:{runner.addresses[0][1]}/"
        assert await discord.accepts_events(url)

        user = {"id": "100", "username": "ada"}
        guild = {"id": "1", "name": "Home"}
        replies = [
            await discord.send_event(url, "APPLICATION_AUTHORIZED", data)
            for data in (
                {"user": user, "scopes": ["bot"], "guild": guild},
                {"user": user, "scopes": ["applications.commands"]},
            )
        ]
        bought = {"id": "5", "sku_id": "6", "application_id": "9", "type": 8}
        # Discord repeats an event when an answer got lost.
        replies += [
            await discord.send_event(url, "ENTITLEMENT_CREATE", bought)
            for _ in range(2)
        ]
        gone = {"user": user}
        replies.append(
            await discord.send_event(url, "APPLICATION_DEAUTHORIZED", gone)
        )
        assert not ended
        asyncio.get_running_loop().call_later(0.1, may_end.set)
    finally:
        # This waits for the handlers.
        await runner.cleanup()
        remove()

    assert ended == [100]
    assert not caplog.messages
    assert {(reply.status, reply.body) for reply in replies} == {(204, b"")}
    assert capsys.readouterr().out.splitlines() == [
        "ada added the app to Home",
        "ada added the app to their own account",
        "There are 1 purchases",
        "There are 1 purchases",
    ]


@pytest.mark.parametrize(
    ("arguments", "variables", "code", "text"),
    [
        (["endpoint_alone.py", "9"], {}, 1, "Check DISCORD_TOKEN"),
        (
            ["endpoint_alone.py", "9"],
            {"DISCORD_TOKEN": "x"},
            1,
            "not the public key",
        ),
        (["endpoint_alone.py"], {}, 2, "application"),
        (["webhook_events_alone.py"], {}, 1, "not the public key"),
    ],
)
def test_what_is_missing_is_explained_at_once(
    arguments, variables, code, text
):
    names = {"DISCORD_TOKEN", "DISCORD_PUBLIC_KEY"}
    environment = {k: v for k, v in os.environ.items() if k not in names}
    result = subprocess.run(
        [sys.executable, EXAMPLES / arguments[0], *arguments[1:]],
        env=environment | variables,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == code
    assert text in result.stderr
