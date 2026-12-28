"""The fake must be as strict as Discord, or it hides mistakes."""

import asyncio
import json

import aiohttp
import pytest

import fake_discord
from fake_discord import components
from fake_discord import interactions
from fake_discord import rest as fake_rest
from phobos import errors
from phobos import models
from phobos import restful

GREETING = {
    "token": "fake-token",
    "properties": {"os": "linux", "browser": "x", "device": "x"},
    "intents": 0,
}
IDENTIFY = {"op": 2, "d": GREETING}
JOIN = {
    "guild_id": "1",
    "channel_id": "2",
    "self_mute": False,
    "self_deaf": False,
}
SPEAK = {"op": 4, "d": JOIN}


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


SHOWN = {"since": None, "activities": [], "status": "online", "afk": False}
MEMBERS = {"guild_id": "1", "query": "", "limit": 0}
SOME = {"guild_id": "1", "query": "ad", "limit": 5}
INFO = {"guild_id": "1", "fields": ["status"]}


@pytest.mark.parametrize(
    ("opcode", "payload"),
    [
        (3, SHOWN),
        (3, SHOWN | {"activities": [{"name": "chess", "type": 0}]}),
        (4, JOIN),
        (4, JOIN | {"channel_id": None}),
        (8, SOME),
        (8, {"guild_id": "1", "user_ids": ["1"], "nonce": "a"}),
        (31, {"guild_ids": ["1", "2"]}),
        (43, INFO),
    ],
)
async def test_the_fake_accepts_good_requests(opcode, payload):
    # The unknown opcode ends the talk, so everything before was good.
    request = {"op": opcode, "d": payload}
    assert await talk(IDENTIFY, request, {"op": 99}) == 4001


@pytest.mark.parametrize(
    ("opcode", "payload"),
    [
        (3, None),
        (3, {"status": "online"}),
        (3, SHOWN | {"status": "offline"}),
        (3, SHOWN | {"status": "asleep"}),
        (3, SHOWN | {"activities": [{"name": "", "type": 0}]}),
        (3, SHOWN | {"activities": [{"name": "a", "type": 0, "flags": 0}]}),
        (4, {}),
        (4, JOIN | {"guild_id": 1}),
        (4, JOIN | {"channel_id": 2}),
        (4, JOIN | {"self_mute": None}),
        (4, JOIN | {"self_video": False}),
        (8, {"guild_id": "1"}),
        (8, SOME | {"guild_id": 1}),
        (8, SOME | {"user_ids": ["1"]}),
        (8, {"guild_id": "1", "query": "ad"}),
        (8, SOME | {"limit": 0}),
        (8, SOME | {"limit": 101}),
        (8, SOME | {"nonce": "x" * 33}),
        (8, {"guild_id": "1", "user_ids": []}),
        (8, {"guild_id": "1", "user_ids": ["1"] * 101}),
        # These two need intents, and IDENTIFY has none here.
        (8, MEMBERS),
        (8, SOME | {"presences": True}),
        (31, {"guild_ids": []}),
        (31, {"guild_ids": [1]}),
        (43, INFO | {"fields": []}),
        (43, INFO | {"fields": ["topic"]}),
    ],
)
async def test_the_fake_refuses_bad_requests(opcode, payload):
    assert await talk(IDENTIFY, {"op": opcode, "d": payload}) == 4002


async def test_the_fake_looks_at_the_presence_and_the_intents_of_a_greeting():
    everyone = {"op": 8, "d": MEMBERS}
    d = GREETING | {"intents": 1 << 1, "presence": SHOWN}

    assert await talk({"op": 2, "d": d}, everyone, {"op": 99}) == 4001
    assert await talk({"op": 2, "d": d | {"presence": {}}}) == 4002


@pytest.mark.parametrize(
    "wrong",
    [
        {"intents": "0"},
        {"intents": None},
        {"shard": [0]},
        {"shard": ["0", "1"]},
        {"large_threshold": 0},
        {"properties": {"os": "linux"}},
        {"guild_subscriptions": True},
    ],
)
async def test_the_fake_refuses_a_wrong_greeting(wrong):
    assert await talk({"op": 2, "d": GREETING | wrong}) == 4002


async def test_the_fake_refuses_a_wrong_return():
    good = resume(1)["d"]
    for wrong in ({"seq": None}, {"seq": "1"}, {"session_id": 0}, {"a": 1}):
        assert await talk({"op": 6, "d": good | wrong}) == 4002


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
        # aiohttp answers every goodbye with 1000. That ends no session.
        await fake_discord.until(lambda: discord.connection.close_code)

    assert socket.close_code == 4000
    assert discord.connection.close_code == 1000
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


def field(kind=4, **changes):
    """Returns a question with a field that Discord accepts."""
    more = {
        3: {"options": [{"label": "a", "value": "a"}]},
        4: {"style": 1},
        21: {"options": [{"label": n, "value": n} for n in "ab"]},
    }
    inside = {"type": kind, "custom_id": f"x{kind}"} | more.get(kind, {})
    label = changes.pop("label", "Why?")
    return {"type": 18, "label": label, "component": inside | changes}


def form(*parts, **changes):
    known = {"custom_id": "x", "title": "Form", "components": parts}
    return known | changes


@pytest.mark.parametrize(
    "wrong",
    [
        form(),
        form(*(field(custom_id=str(n)) for n in range(6))),
        form(field(), title=""),
        form(field(), title="x" * 46),
        form(field(), custom_id=""),
        form(field(), custom_id="x" * 101),
        form(field(), field()),
        form(field(label="")),
        form(field(label="x" * 46)),
        form(field()["component"]),
        form({"type": 1, "components": [field()["component"]]}),
        form(field(2)),
        form(field(5, disabled=True)),
        form(field(4, min_length=5, max_length=4)),
        form(field(4, max_length=4001)),
        form(field(4, placeholder="x" * 101)),
        form(field(4, label="Old") | {"label": "x" * 46}),
        form(field(3, options=[])),
        form(field(19, max_values=11)),
        form(field(19, file_types=["png"])),
        form(field(19, file_types=[".pdf", ".pdf"])),
        form(field(19, file_types=[f".{n}" for n in range(11)])),
        form(field(21, options=[{"label": "a", "value": "a"}])),
    ],
)
def test_the_fake_refuses_forms_that_discord_refuses(wrong):
    assert list(components.find_form_problems(wrong))


def test_the_fake_takes_good_forms():
    kinds = (3, 4, 5, 19, 23)
    note = {"type": 10, "content": "Read this first"}

    files = field(19, file_types=["image", ".pdf"])

    for good in (
        form(*map(field, kinds)),
        form(note, field(21), field(28), files),
    ):
        assert list(components.find_form_problems(good)) == []


def test_the_fake_refuses_rows_that_discord_refuses():
    button = {"type": 2, "style": 1, "label": "x", "custom_id": "a"}
    menu = {"type": 5, "custom_id": "b"}

    def problems(*parts: dict) -> list:
        row = {"type": 1, "components": list(parts)}
        return list(components.find_message_problems([row]))

    assert problems(button) == problems(menu) == []
    for wrong in (
        [],
        [button, menu],
        [button, button],
        [button | {"custom_id": "x" * 101}],
        [button | {"label": "x" * 81}],
        [menu | {"min_values": 0}],
        [menu | {"max_values": 26}],
        [menu | {"placeholder": "x" * 151}],
        [button | {"custom_id": str(n)} for n in range(6)],
    ):
        assert problems(*wrong)


def test_the_fake_finds_twins_below_a_title_too():
    button = {"type": 2, "style": 1, "label": "x", "custom_id": "a"}
    row = {"type": 1, "components": [button]}
    fold = {"type": 24, "items": [{"label": "x", "components": [row]}]}
    gallery = {"type": 12, "items": [{"media": {"url": "https://x.y/z"}}]}

    assert not list(components.find_message_problems([fold, gallery]))
    assert list(components.find_message_problems([fold, row]))
    assert list(components.find_message_problems([fold, fold]))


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


async def greet(url: str, shard: tuple[int, int]) -> dict | int | None:
    """Starts one shard, and returns the answer or the close code."""
    async with (
        aiohttp.ClientSession() as http,
        http.ws_connect(url) as socket,
    ):
        await socket.receive_json()  # HELLO
        await socket.send_json({"op": 2, "d": GREETING | {"shard": shard}})
        answer = await socket.receive()
        if answer.type is aiohttp.WSMsgType.TEXT:
            return json.loads(answer.data)
        return socket.close_code


async def test_the_fake_refuses_shards_that_start_too_early():
    async with fake_discord.FakeGateway() as discord:
        discord.max_concurrency = 2
        first = await greet(discord.url, (0, 4))
        other_group = await greet(discord.url, (1, 4))
        too_early = await greet(discord.url, (2, 4))
        discord.start_pause = 0
        in_time = await greet(discord.url, (2, 4))

        assert discord.refused_starts == 1
        assert discord.find_session(2) is discord.session

    assert isinstance(first, dict)
    assert isinstance(other_group, dict)
    assert isinstance(in_time, dict)
    assert first["d"]["shard"] == [0, 4]
    assert other_group["d"]["shard"] == [1, 4]
    assert too_early == {"op": 9, "d": False, "s": None, "t": None}
    assert in_time["d"]["shard"] == [2, 4]


async def test_the_fake_can_refuse_one_shard():
    async with fake_discord.FakeGateway() as discord:
        discord.refusals = {1: 4010}

        assert isinstance(await greet(discord.url, (0, 2)), dict)
        assert await greet(discord.url, (1, 2)) == 4010
        assert [session.shard for session in discord.sessions] == [(0, 2)]
