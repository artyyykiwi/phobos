"""How long a client waits for a connection, and what it keeps."""

import asyncio
from collections.abc import AsyncIterator
import gc
from typing import Any

import aiohttp
import pytest

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from fake_discord import waiting
from phobos import errors
from phobos import restful
from phobos.restful import people
from phobos.restful import transport
from rest import helpers


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        helpers.allow(server, "ada")
        yield server


# Time.


async def test_every_client_knows_how_long_it_waits(
    discord: fake_rest.FakeREST, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[aiohttp.ClientTimeout] = []
    request = aiohttp.ClientSession.request

    def note(*args: Any, **options: Any) -> Any:
        seen.append(options["timeout"])
        return request(*args, **options)

    monkeypatch.setattr(aiohttp.ClientSession, "request", note)
    async with restful.RESTClient(fake_rest.TOKEN, url=discord.url) as bot:
        await bot.get_current_user()
    async with helpers.make_client(discord) as tokens:
        await tokens.get_client_credentials_token(["identify"])
        await tokens.person("ada").get_current_user()

    # Only a bot may wait for a free connection as long as it takes.
    waits = [(one.connect, one.sock_connect, one.sock_read) for one in seen]
    assert waits == [(None, 10, 30), (10, 10, 30), (10, 10, 10)]
    # A large file may take its time.
    assert {one.total for one in seen} == {None}


async def test_nobody_waits_for_a_free_connection_without_end(
    discord: fake_rest.FakeREST, monkeypatch: pytest.MonkeyPatch
) -> None:
    helpers.repeat(lambda: discord.lag_next(2), 100)
    async with helpers.make_client(discord) as tokens:
        # aiohttp has 100 connections, and now all of them are busy.
        busy = [
            asyncio.create_task(tokens.person(f"{number}").get_current_user())
            for number in range(100)
        ]
        await waiting.until(lambda: len(discord.calls) == 100)
        monkeypatch.setattr(people, "LONGEST_WAIT", 0.1)

        with pytest.raises(errors.UnreachableError, match="ConnectionTimeout"):
            await tokens.person("ada").get_current_user()

        assert not any(task.done() for task in busy)
        for task in busy:
            task.cancel()
        await asyncio.wait(busy)
    assert len(discord.calls) == 100


async def test_a_message_that_found_no_connection_in_time_is_sent_again(
    discord: fake_rest.FakeREST, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(transport, "PAUSES", (0.01,))
    connect = aiohttp.TCPConnector.connect
    tries: list[object] = []

    async def connect_late(*args: Any, **options: Any) -> Any:
        tries.append(args)
        if len(tries) == 1:
            raise TimeoutError  # As if it had waited all the time.
        return await connect(*args, **options)

    monkeypatch.setattr(aiohttp.TCPConnector, "connect", connect_late)

    # Discord has not seen it, so nothing can happen twice.
    async with restful.RESTClient(fake_rest.TOKEN, url=discord.url) as bot:
        await bot.request(
            "POST", "/channels/5/messages", json={"content": "x"}
        )

    assert (len(tries), len(discord.calls)) == (2, 1)


# What a client keeps, and what it leaves behind.


async def test_a_bot_keeps_the_cookies_of_discord(
    discord: fake_rest.FakeREST,
) -> None:
    # The guard in front of Discord recognises a program by them.
    discord.refuse_next(404, headers={"Set-Cookie": "guard=x"})
    # An address without a name would get no cookie from anybody.
    url = discord.url.replace("127.0.0.1", "localhost")

    async with restful.RESTClient(fake_rest.TOKEN, url=url) as bot:
        with pytest.raises(errors.NotFoundError):
            await bot.get_current_user()
        await bot.get_current_user()

    assert discord.calls[1].headers["Cookie"] == "guard=x"


async def test_a_closed_client_leaves_nothing_open(
    discord: fake_rest.FakeREST,
) -> None:
    complaints: list[str] = []
    asyncio.get_running_loop().set_exception_handler(
        lambda _, context: complaints.append(context["message"])
    )

    async with helpers.make_client(discord) as tokens:
        await tokens.get_client_credentials_token(["identify"])
    gc.collect()  # An open session complains when Python removes it.

    assert not complaints


async def test_a_slash_at_the_end_of_the_address_does_no_harm(
    discord: fake_rest.FakeREST,
) -> None:
    url = f"{discord.url}/"

    async with restful.TokenClient(
        fake_oauth.CLIENT_ID, fake_oauth.SECRET, url=url
    ) as tokens:
        await helpers.exchange(discord, tokens)
        await tokens.person("ada").get_current_user()
    async with restful.RESTClient(fake_rest.TOKEN, url=url) as bot:
        await bot.get_current_user()

    paths = [call.path for call in discord.calls]
    assert paths == ["/oauth2/token", "/users/@me", "/users/@me"]
