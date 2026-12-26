"""The fake must be as strict as Discord, or it hides mistakes."""

import asyncio
import json

import aiohttp
import pytest

import fake_discord

IDENTIFY = {"op": 2, "d": {"token": "fake-token"}}
SPEAK = {"op": 4, "d": {}}


def resume(seq: int) -> dict:
    d = {"token": "fake-token", "session_id": "session-0", "seq": seq}
    return {"op": 6, "d": d}


async def talk(*frames: object) -> int | None:
    """Says all this without waiting, and returns the close code."""
    async with (
        fake_discord.FakeGateway() as discord,
        aiohttp.ClientSession() as http,
        http.ws_connect(discord.url) as socket,
    ):
        for frame in frames:
            await socket.send_str(json.dumps(frame))
        async for _ in socket:
            pass
        return socket.close_code


@pytest.mark.parametrize(
    ("code", "frames"),
    [
        (4001, [IDENTIFY, {"op": 99}]),
        (4002, ["no object"]),
        (4002, [IDENTIFY, SPEAK | {"d": "x" * 4096}]),
        (4003, [SPEAK]),
        (4004, [{"op": 2, "d": {"token": "wrong"}}]),
        (4005, [IDENTIFY, IDENTIFY]),
        (4008, [IDENTIFY, *[SPEAK] * 120]),
    ],
)
async def test_the_fake_refuses_what_discord_refuses(code, frames):
    assert await talk(*frames) == code


@pytest.mark.parametrize(("code", "answer"), [(4000, "RESUMED"), (1000, None)])
async def test_only_some_codes_end_a_session(code, answer):
    async with (
        fake_discord.FakeGateway() as discord,
        aiohttp.ClientSession() as http,
    ):
        async with http.ws_connect(discord.url) as socket:
            await socket.receive_json()  # HELLO
            await socket.send_json(IDENTIFY)
            await socket.receive_json()  # READY
            await socket.close(code=code)
        async with http.ws_connect(discord.url) as socket:
            await socket.receive_json()
            await socket.send_json(resume(1))
            assert (await socket.receive_json())["t"] == answer


async def test_the_fake_hangs_up_when_heartbeats_are_missing():
    async with (
        fake_discord.FakeGateway() as discord,
        aiohttp.ClientSession() as http,
    ):
        discord.heartbeat_interval = 0.05
        async with http.ws_connect(discord.url) as socket:
            await socket.send_json(IDENTIFY)
            for _ in range(20):  # Two intervals.
                await socket.send_json({"op": 1, "d": None})
                await asyncio.sleep(0.005)
            assert discord.connection.close_code is None
            async for _ in socket:
                pass

    assert socket.close_code == 4000
    assert not discord.session.is_over


async def test_the_fake_refuses_a_number_from_the_future():
    async with (
        fake_discord.FakeGateway() as discord,
        aiohttp.ClientSession() as http,
    ):
        async with http.ws_connect(discord.url) as socket:
            await socket.send_json(IDENTIFY)
            await fake_discord.until(lambda: discord.sessions)
            discord.connection.drop()
        async with http.ws_connect(discord.url) as socket:
            await socket.send_json(resume(5))
            async for _ in socket:
                pass
            assert socket.close_code == 4007
