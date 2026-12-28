"""What a bot asks over the gateway, and what it shows of itself."""

import asyncio
from collections.abc import AsyncIterator
import functools
import time

import pytest

import fake_discord
from phobos import errors
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import models
from phobos.gateway import frames
from phobos.gateway import limits
from phobos.gateway import session as session_lib

Opcode = fake_discord.Opcode
Intents = intents.Intents
Presence = gateway.Presence
Activity = models.Activity

CHESS = Presence(activity=Activity(name="chess"))
BUSY = Presence(status=models.Status.DND)


@pytest.fixture
async def discord() -> AsyncIterator[fake_discord.FakeGateway]:
    async with fake_discord.FakeGateway() as fake:
        yield fake


@pytest.fixture(autouse=True)
def quick_return(monkeypatch) -> None:
    """Shortens the waits that grow, to be fast."""
    quick = functools.partial(limits.Backoff, first=0.05)
    monkeypatch.setattr(limits, "Backoff", quick)


def connect(
    discord, wanted: intents.Intents = Intents.GUILDS, **more
) -> gateway.GatewayClient:
    return gateway.GatewayClient(
        discord.token, intents=wanted, url=discord.url, **more
    )


def sent(discord, opcode: Opcode) -> list:
    """Returns what came with every request of this kind, in order."""
    return [
        payload
        for connection in discord.connections
        for payload in connection.payloads(opcode)
    ]


async def ask(discord, opcode: Opcode, request, **more) -> dict:
    """Makes one request, and returns what went over the wire."""
    async with asyncio.timeout(5), connect(discord, **more) as client:
        await request(client)
        await fake_discord.until(lambda: sent(discord, opcode))
        # Discord has read it and has nothing against it.
        await discord.connection.send(Opcode.HEARTBEAT)
        await fake_discord.until(
            lambda: discord.connection.payloads(Opcode.HEARTBEAT)
        )
        assert discord.connection.close_code is None
        assert len(discord.connections) == 1
    [payload] = sent(discord, opcode)
    return payload


# What the bot shows


async def test_a_presence_goes_out_as_discord_wants_it(discord):
    presence = Presence(
        status=models.Status.DND,
        activity=Activity(
            name="chess",
            type=models.ActivityType.STREAMING,
            state="Round 2",
            url="https://twitch.tv/ada",
        ),
    )

    payload = await ask(
        discord,
        Opcode.UPDATE_PRESENCE,
        lambda client: client.update_presence(presence),
    )

    assert payload == {
        "since": None,
        "activities": [
            {
                "name": "chess",
                "type": 1,
                "state": "Round 2",
                "url": "https://twitch.tv/ada",
            }
        ],
        "status": "dnd",
        "afk": False,
    }


async def test_an_empty_presence_is_only_online(discord):
    payload = await ask(
        discord,
        Opcode.UPDATE_PRESENCE,
        lambda client: client.update_presence(Presence()),
    )

    assert payload == {
        "since": None,
        "activities": [],
        "status": "online",
        "afk": False,
    }


async def test_an_idle_bot_says_since_when(discord):
    before = time.time() * 1000
    payload = await ask(
        discord,
        Opcode.UPDATE_PRESENCE,
        lambda client: client.update_presence(
            Presence(status=models.Status.IDLE)
        ),
    )

    assert before - 1 <= payload["since"] <= time.time() * 1000 + 1


async def test_a_custom_status_is_only_a_text(discord):
    text = Activity(type=models.ActivityType.CUSTOM, state="Counting ants")
    payload = await ask(
        discord,
        Opcode.UPDATE_PRESENCE,
        lambda client: client.update_presence(Presence(activity=text)),
    )

    [activity] = payload["activities"]
    assert activity == {
        "name": "Custom Status",  # Discord refuses one without a name.
        "type": 4,
        "state": "Counting ants",
    }


async def test_the_first_presence_is_part_of_the_greeting(discord):
    async with asyncio.timeout(5), connect(discord, presence=CHESS) as client:
        await anext(client)

    assert discord.session.identify["presence"] == {
        "since": None,
        "activities": [{"name": "chess", "type": 0}],
        "status": "online",
        "afk": False,
    }
    assert not sent(discord, Opcode.UPDATE_PRESENCE)


async def test_without_a_presence_the_greeting_has_none(discord):
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)

    assert "presence" not in discord.session.identify


async def test_a_new_session_gets_the_newest_presence(discord):
    # Discord forgets it together with the old session.
    async with asyncio.timeout(5), connect(discord, presence=CHESS) as client:
        await anext(client)
        await client.update_presence(BUSY)
        await fake_discord.until(lambda: sent(discord, Opcode.UPDATE_PRESENCE))
        await discord.connection.close(4009)
        await fake_discord.until(lambda: len(discord.sessions) == 2)

    old, new = [each.identify["presence"] for each in discord.sessions]
    assert old["activities"]
    assert old["status"] == "online"
    assert not new["activities"]
    assert new["status"] == "dnd"


async def test_a_presence_that_was_lost_on_a_dead_line_is_sent_again(discord):
    # Discord keeps the session, but it never heard of the change.
    async with asyncio.timeout(5), connect(discord, presence=CHESS) as client:
        await anext(client)
        line = discord.connection
        line.stop_reading()
        await client.update_presence(BUSY)
        await fake_discord.until(lambda: line.unread)
        line.drop()
        await fake_discord.until(lambda: sent(discord, Opcode.UPDATE_PRESENCE))

    assert not line.payloads(Opcode.UPDATE_PRESENCE)
    assert len(discord.sessions) == 1
    [payload] = sent(discord, Opcode.UPDATE_PRESENCE)
    assert payload["status"] == "dnd"


async def lose_line(discord, *channels: int | None) -> list:
    """Moves on a dead line, and returns what the next line hears.

    Args:
        discord: The fake Discord.
        *channels: Where the bot goes in server 1, one after the other.
            `None` leaves.
    """
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        line = discord.connection
        line.stop_reading()
        for channel in channels:
            await client.update_voice_state(1, channel)
        await fake_discord.until(lambda: line.unread == len(channels))
        line.drop()
        await fake_discord.until(lambda: len(discord.connections) > 1)
        # It goes out last, so all others are there before it.
        await client.request_channel_info(1)
        await fake_discord.until(
            lambda: sent(discord, Opcode.REQUEST_CHANNEL_INFO)
        )
    assert len(discord.sessions) == 1
    assert not line.payloads(Opcode.UPDATE_VOICE_STATE)
    return [
        each["channel_id"] for each in sent(discord, Opcode.UPDATE_VOICE_STATE)
    ]


async def test_a_goodbye_that_was_lost_on_a_dead_line_is_sent_again(discord):
    # Otherwise the bot would stay in the voice channel.
    assert await lose_line(discord, 7, None) == [None]


@pytest.mark.parametrize("channels", [(7,), (None, 7)])
async def test_a_lost_join_is_not_repeated(discord, channels):
    # Somebody may have thrown the bot out meanwhile. And a goodbye from
    # before must not end the new call.
    assert await lose_line(discord, *channels) == []


async def test_a_heartbeat_proves_nothing_about_what_still_waits(
    discord, monkeypatch
):
    """A goodbye that waits for its turn has not arrived yet."""
    is_open = False
    sizes = []

    def wait(limiter, now, *, spare=0) -> float:
        return 0.0 if is_open else 0.01

    monkeypatch.setattr(limits.SendLimiter, "wait", wait)
    monkeypatch.setattr(
        limits.SendLimiter, "count", lambda limiter, now: sizes.append(now)
    )
    discord.heartbeat_interval = 0.1
    async with asyncio.timeout(10), connect(discord) as client:
        await anext(client)
        line = discord.connection
        await client.update_voice_state(1, None)
        count = len(line.payloads(Opcode.HEARTBEAT))
        await fake_discord.until(
            lambda: len(line.payloads(Opcode.HEARTBEAT)) >= count + 3
        )
        line.stop_reading()
        before = len(sizes)
        is_open = True
        await fake_discord.until(lambda: len(sizes) > before)
        await fake_discord.until(lambda: line.unread)
        line.drop()
        await fake_discord.until(
            lambda: sent(discord, Opcode.UPDATE_VOICE_STATE)
        )

    assert not line.payloads(Opcode.UPDATE_VOICE_STATE)


def test_an_answer_confirms_only_what_was_there_before() -> None:
    first, second = (
        frames.UpdateVoiceState(
            guild_id=models.Snowflake(1),
            channel_id=None,
            self_mute=False,
            self_deaf=False,
        )
        for _ in range(2)
    )
    session = session_lib.Session(
        frames.Identify(
            token=models.Secret("t"),
            intents=Intents.GUILDS,
            properties=frames.Properties(),
        ),
        url="ws://x",
    )
    session.move(first)
    seen = session.goodbyes
    session.move(second)

    session.confirm(seen)
    [left] = session.goodbyes
    assert left is second

    session.confirm([second])
    assert not session.goodbyes


async def test_a_new_session_needs_no_goodbye(discord):
    # The calls ended together with the old one.
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await client.update_voice_state(1, None)
        await fake_discord.until(
            lambda: sent(discord, Opcode.UPDATE_VOICE_STATE)
        )
        for code in (4009, 4000):
            seen = len(discord.connections)
            await discord.connection.close(code)
            await fake_discord.until(
                lambda seen=seen: (
                    len(discord.connections) > seen and client.is_connected
                )
            )
        await client.request_channel_info(1)
        await fake_discord.until(
            lambda: sent(discord, Opcode.REQUEST_CHANNEL_INFO)
        )

    assert len(discord.sessions) == 2
    assert len(sent(discord, Opcode.UPDATE_VOICE_STATE)) == 1


async def test_a_goodbye_that_discord_has_heard_is_not_repeated(discord):
    discord.heartbeat_interval = 0.1
    async with asyncio.timeout(10), connect(discord) as client:
        await anext(client)
        line = discord.connection
        await client.update_voice_state(1, None)
        await fake_discord.until(
            lambda: line.payloads(Opcode.UPDATE_VOICE_STATE)
        )
        count = len(line.payloads(Opcode.HEARTBEAT))
        # The answer to the second one proves it in any case.
        await fake_discord.until(
            lambda: len(line.payloads(Opcode.HEARTBEAT)) >= count + 3
        )
        line.drop()
        await fake_discord.until(lambda: len(discord.connections) > 1)
        await client.request_channel_info(1)
        await fake_discord.until(
            lambda: sent(discord, Opcode.REQUEST_CHANNEL_INFO)
        )

    assert len(discord.sessions) == 1
    assert len(sent(discord, Opcode.UPDATE_VOICE_STATE)) == 1


async def test_a_new_session_does_not_get_a_presence_twice(discord):
    async with asyncio.timeout(5), connect(discord, presence=CHESS) as client:
        await anext(client)
        await discord.connection.close(4009)
        await fake_discord.until(lambda: len(discord.sessions) == 2)
        await client.request_channel_info(1)
        await fake_discord.until(
            lambda: sent(discord, Opcode.REQUEST_CHANNEL_INFO)
        )

    assert not sent(discord, Opcode.UPDATE_PRESENCE)


async def test_a_change_that_raises_changes_nothing(discord):
    client = connect(discord, presence=CHESS)
    with pytest.raises(errors.NotConnectedError):
        await client.update_presence(BUSY)
    async with asyncio.timeout(5), client:
        await anext(client)

    assert discord.session.identify["presence"]["status"] == "online"


async def test_of_many_changes_without_a_connection_the_newest_goes_out(
    discord,
):
    # Discord allows only a few changes, and nobody needs the old ones.
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await discord.connection.close(4000)
        await fake_discord.until(lambda: discord.connection.close_code)
        await client.update_voice_state(1, 2)
        for number in range(50):
            game = Activity(name=f"game {number}")
            await client.update_presence(Presence(activity=game))
        await client.update_voice_state(2, 2)
        await fake_discord.until(
            lambda: len(sent(discord, Opcode.UPDATE_VOICE_STATE)) == 2
        )

    [payload] = sent(discord, Opcode.UPDATE_PRESENCE)
    assert payload["activities"][0]["name"] == "game 49"


async def test_changes_while_the_limit_is_reached_lose_nothing_else(
    discord, monkeypatch
):
    # The oldest frame is on its way out while a newer one replaces it.
    small = functools.partial(limits.SendLimiter, most=2, seconds=0.2)
    monkeypatch.setattr(limits, "SendLimiter", small)
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        await client.update_voice_state(1, 2)
        await fake_discord.until(
            lambda: sent(discord, Opcode.UPDATE_VOICE_STATE)
        )
        for number in range(3):
            game = Activity(name=f"game {number}")
            await client.update_presence(Presence(activity=game))
            await client.update_voice_state(10 + number, 2)
            await asyncio.sleep(0)
            await asyncio.sleep(0)
        await fake_discord.until(
            lambda: len(sent(discord, Opcode.UPDATE_VOICE_STATE)) == 4
        )

    servers = [
        each["guild_id"] for each in sent(discord, Opcode.UPDATE_VOICE_STATE)
    ]
    games = [
        each["activities"][0]["name"]
        for each in sent(discord, Opcode.UPDATE_PRESENCE)
    ]
    assert servers == ["1", "10", "11", "12"]
    assert games in (["game 0", "game 2"], ["game 2"])


def stream(url: str | None) -> gateway.Presence:
    kind = models.ActivityType.STREAMING
    return Presence(activity=Activity(name="chess", type=kind, url=url))


@pytest.mark.parametrize(
    "url",
    [
        "https://twitch.tv/ada",
        "https://www.twitch.tv/discord",
        "https://www.youtube.com/watch?v=abc",
    ],
)
def test_a_stream_can_be_on_twitch_or_youtube(url):
    assert stream(url).activity.url == url


@pytest.mark.parametrize(
    ("make", "text"),
    [
        (lambda: Presence(status=models.Status.OFFLINE), "INVISIBLE"),
        (lambda: Presence(activity=Activity()), "needs a name"),
        (lambda: Presence(activity=Activity(name=" ")), "needs a name"),
        (
            lambda: Presence(
                activity=Activity(name="x", type=models.ActivityType.CUSTOM)
            ),
            "`state`",
        ),
        (
            lambda: Presence(
                activity=Activity(state=" ", type=models.ActivityType.CUSTOM)
            ),
            "`state`",
        ),
        (lambda: stream(None), "`url`"),
        (lambda: stream("twitch.tv/ada"), "`url`"),
        (lambda: stream("http://twitch.tv/ada"), "`url`"),
        (lambda: stream("https://twitch.tv/"), "`url`"),
        (lambda: stream("https://twitch.tv.example.com/ada"), "`url`"),
        (lambda: stream("See https://twitch.tv/ada"), "`url`"),
        (lambda: stream("https://example.com/twitch.tv/ada"), "`url`"),
        (
            lambda: Presence(
                activity=Activity(
                    name="chess",
                    details="Round 2",
                    emoji=models.PartialEmoji(name="🔥"),
                )
            ),
            "Leave out details, emoji",
        ),
    ],
)
def test_what_discord_would_not_show_raises_at_once(make, text):
    with pytest.raises(ValueError, match=text):
        make()


async def test_every_presence_fits_into_the_greeting(discord):
    # In JSON, some letters need more room than others.
    for letter in ("x", "é", "\n", "🔥"):
        with pytest.raises(ValueError, match="too long"):
            Presence(activity=Activity(name="a" + letter * 3_000))

    discord.token = "t" * 500  # Much longer than a real one.
    long = Presence(
        status=models.Status.INVISIBLE, activity=Activity(name="x" * 2_900)
    )
    async with (
        asyncio.timeout(5),
        connect(
            discord, wanted=~Intents(0), shard=(9_999, 10_000), presence=long
        ) as client,
    ):
        await anext(client)

    assert discord.session.identify["presence"]["status"] == "invisible"


# Members


EVERYONE = Intents.GUILDS | Intents.GUILD_MEMBERS | Intents.GUILD_PRESENCES


@pytest.mark.parametrize(
    ("choice", "payload"),
    [
        ({}, {"query": "", "limit": 0}),
        ({"query": ""}, {"query": "", "limit": 0}),
        (
            {"presences": True, "nonce": "é" * 16},
            {"query": "", "limit": 0, "presences": True, "nonce": "é" * 16},
        ),
        ({"query": "ad"}, {"query": "ad", "limit": 100}),
        ({"query": "ad", "limit": 5}, {"query": "ad", "limit": 5}),
        ({"user_ids": [100, 101]}, {"user_ids": ["100", "101"]}),
        (
            {"user_ids": iter(range(1, 101))},
            {"user_ids": [str(number) for number in range(1, 101)]},
        ),
    ],
)
async def test_requests_for_members_have_the_right_shape(
    discord, choice, payload
):
    wire = await ask(
        discord,
        Opcode.REQUEST_GUILD_MEMBERS,
        lambda client: client.request_guild_members(1, **choice),
        wanted=EVERYONE,
    )

    assert wire == {"guild_id": "1"} | payload


async def test_a_name_or_an_id_needs_no_intent(discord):
    for choice in ({"query": "ad"}, {"user_ids": [100]}):
        await ask(
            discord,
            Opcode.REQUEST_GUILD_MEMBERS,
            lambda client, choice=choice: client.request_guild_members(
                1, **choice
            ),
        )
        discord.connections.clear()


@pytest.mark.parametrize(
    ("choice", "text"),
    [
        ({}, "GUILD_MEMBERS"),
        ({"query": ""}, "GUILD_MEMBERS"),
        ({"query": "ad", "presences": True}, "GUILD_PRESENCES"),
        ({"query": "ad", "user_ids": [100]}, "not both"),
        ({"query": "ad", "limit": 0}, "limit must be from 1 to 100"),
        ({"query": "ad", "limit": 101}, "limit must be from 1 to 100"),
        # Without a word, these would bring everyone, or ignore it.
        ({"limit": 5}, "only with `query`"),
        ({"query": "", "limit": 5}, "only with `query`"),
        ({"user_ids": [100], "limit": 5}, "only with `query`"),
        ({"user_ids": []}, "there are 0"),
        ({"user_ids": range(101)}, "there are 101"),
        ({"query": "ad", "nonce": "é" * 17}, "34 bytes"),
    ],
)
async def test_a_request_that_discord_would_not_answer_raises(
    discord, choice, text
):
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        with pytest.raises(ValueError, match=text):
            await client.request_guild_members(1, **choice)

    assert not sent(discord, Opcode.REQUEST_GUILD_MEMBERS)


async def test_the_answer_comes_as_events_until_the_last_part(discord):
    # Two requests at once, and Discord mixes the parts.
    found: dict[str, list[int]] = {"a": [], "b": []}
    done = set()

    def part(nonce: str, index: int, count: int, *people: int) -> dict:
        return {
            "guild_id": "1",
            "members": [{"user": {"id": str(each)}} for each in people],
            "chunk_index": index,
            "chunk_count": count,
            "nonce": nonce,
        }

    async with (
        asyncio.timeout(5),
        connect(discord, wanted=EVERYONE) as client,
    ):
        await client.request_guild_members(1, nonce="a")
        await client.request_guild_members(1, query="ad", nonce="b")
        await fake_discord.until(
            lambda: len(sent(discord, Opcode.REQUEST_GUILD_MEMBERS)) == 2
        )
        for each in (
            part("a", 0, 2, 100, 101),
            part("b", 0, 1, 100),
            part("a", 1, 2, 102),
        ):
            await discord.send("GUILD_MEMBERS_CHUNK", each)
        async for event in client:
            if isinstance(event, events.GuildMembersChunk):
                assert event.nonce is not None
                found[event.nonce] += [
                    member.user.id for member in event.members if member.user
                ]
                if event.is_last:
                    done.add(event.nonce)
                if done == {"a", "b"}:
                    break

    assert found == {"a": [100, 101, 102], "b": [100]}


# Sounds and voice channels


async def test_a_request_for_sounds_names_all_servers_at_once(discord):
    payload = await ask(
        discord,
        Opcode.REQUEST_SOUNDBOARD_SOUNDS,
        lambda client: client.request_soundboard_sounds(iter([1, 2])),
    )

    assert payload == {"guild_ids": ["1", "2"]}


async def test_too_many_servers_raise_and_none_send_nothing(discord):
    big = 1 << 62
    async with asyncio.timeout(5), connect(discord) as client:
        await anext(client)
        with pytest.raises(errors.PayloadTooLargeError, match="Sounds"):
            await client.request_soundboard_sounds(range(big, big + 190))
        await client.request_soundboard_sounds([])
        # What the text promises must fit.
        await client.request_soundboard_sounds(range(big, big + 180))
        await fake_discord.until(
            lambda: sent(discord, Opcode.REQUEST_SOUNDBOARD_SOUNDS)
        )

    [payload] = sent(discord, Opcode.REQUEST_SOUNDBOARD_SOUNDS)
    assert len(payload["guild_ids"]) == 180


async def test_a_request_for_channel_info_asks_for_both_fields(discord):
    payload = await ask(
        discord,
        Opcode.REQUEST_CHANNEL_INFO,
        lambda client: client.request_channel_info(1),
    )

    assert payload == {
        "guild_id": "1",
        "fields": ["status", "voice_start_time"],
    }


# All of them


REQUESTS = {
    "update_presence": (CHESS,),
    "request_guild_members": (1,),
    "request_soundboard_sounds": ([1],),
    "request_channel_info": (1,),
}


@pytest.mark.parametrize("name", REQUESTS)
async def test_a_request_outside_the_block_raises(discord, name):
    client = connect(discord, wanted=EVERYONE)
    request = getattr(client, name)
    with pytest.raises(errors.NotConnectedError):
        await request(*REQUESTS[name])
    async with client:
        pass
    with pytest.raises(errors.NotConnectedError):
        await request(*REQUESTS[name])


@pytest.mark.parametrize("name", REQUESTS)
async def test_a_request_after_a_final_code_raises_it(discord, name):
    discord.refusal = 4004
    async with (
        asyncio.timeout(5),
        connect(discord, wanted=EVERYONE) as client,
    ):
        with pytest.raises(errors.GatewayClosedError):
            await anext(client)
        with pytest.raises(errors.GatewayClosedError):
            await getattr(client, name)(*REQUESTS[name])


@pytest.mark.parametrize("name", REQUESTS)
async def test_a_request_waits_until_the_client_is_back(discord, name):
    opcode = Opcode[name.upper()]
    async with (
        asyncio.timeout(5),
        connect(discord, wanted=EVERYONE) as client,
    ):
        await anext(client)
        await discord.connection.close(4000)
        await fake_discord.until(lambda: discord.connection.close_code)
        await getattr(client, name)(*REQUESTS[name])
        await fake_discord.until(lambda: sent(discord, opcode))

    opcodes = [frame.opcode for frame in discord.connections[1].received]
    assert opcodes == [Opcode.RESUME, opcode]
