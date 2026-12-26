"""The log tells the story of a bot in a few lines."""

import asyncio
import functools
import platform
import re

import pytest

from bot import bot_room
from bot import stories
import fake_discord
import phobos
from phobos import bot
from phobos import errors
from phobos import events
from phobos import intents
from phobos import interactions
from phobos import plugins
from phobos import sharding
from phobos.gateway import limits

VERSION = f"Phobos {phobos.__version__} on Python {platform.python_version()}"
START = [
    VERSION,
    "Connecting to Discord",
    "Connected to Discord",
    "Online as kiwi in 3 servers",
    "Uploaded 2 commands",
]


def make_bot(room: bot_room.Room, **settings) -> bot.Bot:
    """Returns a bot called kiwi with two commands."""
    room.discord.ready["user"] = {"id": "1", "username": "kiwi"}
    room.discord.ready["guilds"] = [
        {"id": str(number), "unavailable": True} for number in range(20, 23)
    ]
    app = room.make_bot(**settings)

    @app.command()
    async def ping(context: interactions.Context, text: str = "") -> None:
        """Answer."""
        await context.respond("Pong!")

    @app.command()
    async def broken(context: interactions.Context) -> None:
        """Fail."""
        raise LookupError("no such row")

    return app


async def have_uploaded(
    room: bot_room.Room, story: stories.Story, count=1
) -> None:
    """Waits until the start is over."""
    await fake_discord.until(lambda: story.text.count("Uploaded") >= count)


# At INFO.


async def test_a_normal_start_and_end_are_a_few_lines(room) -> None:
    with stories.telling("INFO") as story:
        async with room.running(make_bot(room)):
            await have_uploaded(room, story)

    assert story.lines() == [*START, "The bot has ended"]


async def test_a_calm_day_adds_nothing(room) -> None:
    room.discord.heartbeat_interval = 0.5
    ada = fake_discord.FakePerson(room.api)
    with stories.telling("INFO") as story:
        async with room.running(make_bot(room)):
            await have_uploaded(room, story)
            for _ in range(3):
                await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
                await room.do(ada.use("ping"))
            beats = fake_discord.Opcode.HEARTBEAT
            await fake_discord.until(
                lambda: room.discord.connection.payloads(beats)
            )

    assert story.lines() == [*START, "The bot has ended"]


async def test_one_of_a_kind_is_written_in_the_singular(room) -> None:
    app = room.make_bot()
    room.discord.ready["guilds"] = [{"id": "20", "unavailable": True}]

    @app.command()
    async def ping(context: interactions.Context) -> None:
        """Answer."""

    with stories.telling("INFO") as story:
        async with room.running(
            app, lambda: app.plugins.load(plugins.Plugin("dice"))
        ):
            await have_uploaded(room, story)

    assert "Online as bot in 1 server" in story.lines()
    assert "Uploaded 1 command" in story.lines()
    assert "Loaded the plugin dice" in story.lines()
    assert "Unloaded the plugin dice" in story.lines()


@pytest.mark.parametrize(
    ("code", "is_over", "news"),
    [
        (4000, False, "The connection is back. Nothing was missed"),
        (4009, True, "The connection is back, in a new session"),
    ],
)
async def test_a_lost_connection_says_why_and_that_it_is_back(
    room, code, is_over, news
) -> None:
    with stories.telling("INFO") as story:
        async with room.running(make_bot(room)):
            await have_uploaded(room, story)
            room.discord.session.is_over = is_over
            await room.discord.connection.close(code, "Some reason")
            await fake_discord.until(lambda: news in story.text, seconds=10)

    lost, back = story.lines()[len(START) : -1]
    assert re.fullmatch(
        rf"Lost the connection\. Discord closed it with code {code} "
        r"\(Some reason\)\. Connecting again in \d\.\d seconds",
        lost,
    )
    assert back == news
    assert story.lines("WARNING") == [lost]


@pytest.fixture
def quick(monkeypatch) -> None:
    """Shortens the pause before each new try."""
    backoff = functools.partial(limits.Backoff, first=0.01)
    monkeypatch.setattr(limits, "Backoff", backoff)


@pytest.mark.usefixtures("quick")
async def test_a_start_that_needs_two_tries_has_lost_nothing(room) -> None:
    room.discord.refusal = 4000
    app = make_bot(room)
    with stories.telling("INFO") as story:
        task = asyncio.create_task(app.start())
        await fake_discord.until(lambda: "again" in story.text)
        room.discord.refusal = None
        await have_uploaded(room, story)
        task.cancel()
        await asyncio.wait([task])

    failed = story.lines("WARNING")
    assert [line for line in story.lines() if line not in failed] == [
        *START,
        "The bot has ended",
    ]
    for line in failed:
        assert re.fullmatch(
            r"Could not connect to Discord\. Discord closed it with code 4000 "
            r"\(no reason\)\. Connecting again (now|in \d\.\d seconds)",
            line,
        )


@pytest.mark.usefixtures("quick")
async def test_without_a_network_the_log_says_so_and_why(room) -> None:
    room.discord.url = "ws://127.0.0.1:9"
    app = make_bot(room)
    with stories.telling("INFO") as story:
        task = asyncio.create_task(app.start())
        await fake_discord.until(lambda: story.text.count("again") > 1)
        task.cancel()
        await asyncio.wait([task])

    for line in story.lines("WARNING"):
        assert line.startswith(
            "Could not connect to Discord. ClientConnectorError: Cannot "
        )


@pytest.mark.usefixtures("quick")
async def test_a_long_outage_loses_the_connection_only_once(room) -> None:
    with stories.telling("INFO") as story:
        async with room.running(make_bot(room)):
            await have_uploaded(room, story)
            room.discord.refusal = 4000
            room.discord.connection.drop()
            await fake_discord.until(lambda: "Could not" in story.text)
            room.discord.refusal = None
            await fake_discord.until(lambda: "is back" in story.text)

    lost, *failed, back = story.lines()[len(START) : -1]
    assert lost.startswith("Lost the connection. The network cut it")
    assert all(line.startswith("Could not connect") for line in failed)
    assert back == "The connection is back. Nothing was missed"


async def test_a_connection_that_lived_long_comes_back_now(
    room, monkeypatch
) -> None:
    monkeypatch.setattr(limits.Backoff, "after", lambda *_: 0.0)
    with stories.telling("INFO") as story:
        async with room.running(make_bot(room)):
            await have_uploaded(room, story)
            await room.discord.connection.send(
                fake_discord.Opcode.RECONNECT, None
            )
            await fake_discord.until(lambda: "is back" in story.text)

    assert (
        "Lost the connection. Discord asked for a new one. Connecting again "
        "now"
    ) in story.lines("INFO")


def make_sharded_bot(
    room: bot_room.Room, count: int, *, numbers: list[int] | None = None
) -> bot.Bot:
    """Returns a bot called kiwi with several connections."""
    return make_bot(
        room,
        gateway_client=sharding.ShardedGateway(
            bot_room.TOKEN,
            intents=intents.UNPRIVILEGED,
            count=count,
            numbers=numbers,
            max_concurrency=count,
            url=room.discord.url,
        ),
    )


async def test_many_shards_are_a_few_lines_too(room) -> None:
    with stories.telling("INFO") as story:
        async with room.running(make_sharded_bot(room, 12)):
            await have_uploaded(room, story)
            await fake_discord.until(lambda: "Online" in story.text)

    first, connecting, *others, end = story.lines()
    assert (first, connecting, end) == (
        VERSION,
        "Connecting to Discord with 12 shards",
        "The bot has ended",
    )
    assert sorted(others) == [
        "Online as kiwi in 36 servers on 12 shards",
        "Uploaded 2 commands",
    ]


async def test_shards_that_run_elsewhere_are_not_missed(room) -> None:
    with stories.telling("INFO") as story:
        async with room.running(make_sharded_bot(room, 9, numbers=[4, 7])):
            await fake_discord.until(lambda: "Online" in story.text)

    assert "Online as kiwi in 6 servers on 2 shards" in story.lines()


async def test_a_lost_shard_says_which_one_it_is(room, monkeypatch) -> None:
    monkeypatch.setattr("phobos.sharding.turns._PAUSE", 0.05)
    with stories.telling("INFO") as story:
        async with room.running(make_sharded_bot(room, 2)):
            await have_uploaded(room, story)
            await fake_discord.until(lambda: "Online" in story.text)
            await room.discord.find_session(1).connection.close(4009)
            await fake_discord.until(lambda: "is back" in story.text)
            # The bot has heard of the new session too.
            await room.do(fake_discord.FakePerson(room.api).use("ping"))

    lost, back = story.lines()[-3:-1]
    assert lost.startswith("Shard 1 of 2: Lost the connection. Discord")
    assert back == "Shard 1 of 2: The connection is back, in a new session"
    assert story.text.count("Online as") == 1


async def test_one_shard_is_written_in_the_singular(room) -> None:
    with stories.telling("INFO") as story:
        async with room.running(make_sharded_bot(room, 1)):
            await fake_discord.until(lambda: "Online" in story.text)

    assert "Connecting to Discord with 1 shard" in story.lines()
    assert "Online as kiwi in 3 servers" in story.lines()


async def test_shards_that_are_refused_together_are_one_error(room) -> None:
    room.discord.refusal = 4004
    with (
        stories.telling("INFO") as story,
        pytest.raises(errors.GatewayClosedError),
    ):
        await make_sharded_bot(room, 4).start()

    (line,) = story.lines("WARNING", "ERROR", "CRITICAL")
    assert re.fullmatch(
        r"Shard \d of 4 has ended, so the others close too\. Discord closed "
        r"the gateway with 4004\. The token is wrong\. .*portal\.",
        line,
    )


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A package with two plugins in files."""
    monkeypatch.syspath_prepend(tmp_path)
    for name in ("feats", "feats/dice", "feats/music"):
        path = tmp_path / name
        path.mkdir()
        path.joinpath("__init__.py").write_text(
            "from phobos import plugins\n"
            f"plugin = plugins.Plugin({path.name!r})\n",
            encoding="utf-8",
        )
    return tmp_path


async def test_plugins_are_named_when_they_come_and_go(room, folder) -> None:
    app = room.make_bot()
    with stories.telling("INFO") as story:
        async with room.running(app, lambda: app.plugins.load_folder("feats")):
            await app.plugins.reload("dice")
            await app.plugins.unload("dice")

    assert [line for line in story.lines() if "plugin" in line] == [
        "Loaded the plugins dice, music",
        "Reloaded the plugin dice",
        "Unloaded the plugin dice",
        "Unloaded the plugin music",
    ]


async def test_what_did_not_load_is_not_called_loaded(room) -> None:
    app = room.make_bot()
    bad = plugins.Plugin("bad", needs=["nobody"])
    with stories.telling("INFO") as story, pytest.raises(errors.PluginError):
        await app.start(lambda: app.plugins.load(bad))

    assert story.lines() == [VERSION]


# Problems.


async def test_a_failure_is_one_record_with_its_traceback(room) -> None:
    app = make_bot(room)
    ada = fake_discord.FakePerson(room.api)

    @app.listen()
    async def hears(event: events.MessageCreate) -> None:
        raise ValueError("the handler broke")

    with stories.telling("DEBUG") as story:
        async with room.running(app):
            await have_uploaded(room, story)
            await room.do(ada.use("broken"))
            await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
            await fake_discord.until(lambda: "handler broke" in story.text)

    assert story.lines("WARNING", "ERROR", "CRITICAL") == [
        "/broken failed",
        "hears failed on MessageCreate",
    ]
    assert story.text.count("LookupError: no such row") == 1
    assert story.text.count("ValueError: the handler broke") == 1
    assert story.text.count("    Traceback (most recent call last):") == 2


async def test_a_refused_token_is_one_error(room) -> None:
    room.discord.refusal = 4004
    with (
        stories.telling("DEBUG") as story,
        pytest.raises(errors.GatewayClosedError),
    ):
        await make_bot(room).start()

    (line,) = story.lines("WARNING", "ERROR", "CRITICAL")
    assert line.startswith("The gateway stopped. Discord closed the gateway")
    assert "Copy it again from the developer portal" in line
    assert story.lines("INFO")[-1] == "The bot has ended"


# At DEBUG.


async def test_debug_shows_events_calls_commands_plugins_and_beats(
    room,
) -> None:
    room.discord.heartbeat_interval = 0.5
    app = make_bot(room)
    ada = fake_discord.FakePerson(room.api)
    with stories.telling("DEBUG") as story:
        async with room.running(
            app, lambda: app.plugins.load(bot_room.Noted("dice", []))
        ):
            await have_uploaded(room, story)
            await room.do(ada.use("ping"))
            await fake_discord.until(lambda: "/ping took" in story.text)
            await fake_discord.until(lambda: "heartbeat" in story.text)

    for pattern in (
        r"DEBUG   phobos\.plugins   The plugin 'dice' loads",
        r"DEBUG   phobos\.gateway   The event INTERACTION_CREATE came",
        r"DEBUG   phobos\.gateway   Discord answered a heartbeat after "
        r"\d{1,4} ms",
        r"DEBUG   phobos\.restful   PUT /applications/9/commands: 200 after "
        r"\d+ ms",
        r"DEBUG   phobos\.interactions /ping took \d+ ms",
        r"DEBUG   phobos\.plugins   The plugin 'dice' unloads",
        r"DEBUG   phobos\.plugins   The plugin 'dice' closes its running work",
    ):
        assert re.search(f" {pattern}$", story.text, re.MULTILINE), pattern
