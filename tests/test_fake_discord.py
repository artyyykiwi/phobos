"""The fake must be as strict as Discord, or it hides mistakes."""

import asyncio
import json

import aiohttp
import pytest

import fake_discord
from fake_discord import interactions
from fake_discord import rest as fake_rest
from phobos import errors
from phobos import models
from phobos import restful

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


# Commands and answers.

TEXT = {"type": 3, "name": "a", "description": "A"}
CHOICE = {"name": "a", "value": "a"}


def command(**changes: object) -> dict:
    return {"type": 1, "name": "a", "description": "A"} | changes


@pytest.mark.parametrize(
    ("commands", "text"),
    [
        ([command(name="Big")], "regex"),
        ([command(name="two words")], "regex"),
        ([command(name="a" * 33)], "regex"),
        ([command(description="")], "between 1 and 100"),
        ([command(description="x" * 101)], "between 1 and 100"),
        ([command(), command()], "unique"),
        ([command(name=f"c{n}") for n in range(101)], "(100)"),
        ([command(type=2, description="")] * 16, "(15)"),
        ([command(type=2)], "Context menus"),
        ([command(type=3, name="", description="")], "between 1 and 32"),
        ([command(options=[TEXT, TEXT])], "names must be unique"),
        (
            [command(options=[TEXT | {"name": f"o{n}"} for n in range(26)])],
            "25 or fewer",
        ),
        (
            [command(options=[TEXT, TEXT | {"name": "b", "required": True}])],
            "Required options",
        ),
        ([command(options=[TEXT, command(name="b")])], "beside options"),
        (
            [command(options=[command(options=[command()])])],
            "not valid here",
        ),
        ([command(options=[command(type=2, options=[TEXT])])], "only sub-"),
        ([command(options=[TEXT | {"type": 6, "choices": [CHOICE]}])], "type"),
        (
            [
                command(
                    options=[
                        TEXT | {"autocomplete": True, "choices": [CHOICE]}
                    ]
                )
            ],
            "exclude",
        ),
        (
            [command(options=[TEXT | {"choices": [CHOICE] * 26}])],
            "25 or fewer",
        ),
        (
            [command(options=[TEXT | {"choices": [CHOICE | {"name": ""}]}])],
            "between 1 and 100",
        ),
        ([command(options=[TEXT | {"min_value": 1}])], "Only numbers"),
        (
            [command(options=[TEXT | {"type": 4, "max_length": 1}])],
            "Only text",
        ),
        (
            [
                command(
                    options=[
                        command(
                            name=f"s{n}",
                            options=[
                                TEXT
                                | {"name": f"o{m}", "description": "x" * 99}
                                for m in range(4)
                            ],
                        )
                        for n in range(20)
                    ]
                )
            ],
            "maximum size",
        ),
    ],
)
def test_the_fake_refuses_commands_that_discord_refuses(commands, text):
    assert text in str(list(interactions.find_problems(commands)))


def test_the_fake_takes_good_commands():
    group = command(
        name="group",
        options=[
            command(options=[TEXT | {"required": True}]),
            command(type=2, name="more", options=[command(options=[TEXT])]),
        ],
    )
    good = [command(name="ä-ñ_1"), group, command(type=2, description="")]

    assert list(interactions.find_problems(good)) == []


@pytest.mark.parametrize(
    ("kind", "answer", "code"),
    [
        (2, {"type": 4}, None),
        (2, {"type": 5, "data": {"flags": 64}}, None),
        (2, {"type": 5, "data": {"flags": 4}}, 50035),
        (2, {"type": 6}, 50035),
        (2, {"type": 7}, 50035),
        (2, {"type": 8, "data": {"choices": []}}, 50035),
        (3, {"type": 6}, None),
        (4, {"type": 8, "data": {"choices": [CHOICE] * 25}}, None),
        (4, {"type": 8, "data": {"choices": [CHOICE] * 26}}, 50035),
        (4, {"type": 4}, 50035),
        (5, {"type": 6}, None),
        (5, {"type": 9}, 50035),
    ],
)
def test_the_fake_takes_only_answers_that_fit(kind, answer, code):
    message = {"id": "1"} if kind in {3, 5} else None
    used = interactions.FakeInteraction(kind, message)

    problem = used.find_problem(answer)

    assert (problem and problem[1]) == code
    used.at -= 3.1
    assert used.find_problem(answer) == (404, 10062, "Unknown interaction")


async def test_the_fake_turns_a_follow_up_after_thinking_into_an_edit():
    one_time = models.Secret("one-time")
    async with (
        fake_discord.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as rest,
    ):
        await rest.create_answer(1, one_time, 5)
        await rest.send_follow_up(9, one_time, "My secret", private=True)

        # This is the trap: the follow-up wanted to be private.
        assert discord.public == ["", "My secret"]
        assert discord.channels[0] == []
        await rest.send_follow_up(9, one_time, "My secret", private=True)
        assert discord.public == ["", "My secret"]

        await rest.delete_answer(9, one_time)
        with pytest.raises(errors.NotFoundError):
            await rest.edit_answer(9, one_time, "Gone")
