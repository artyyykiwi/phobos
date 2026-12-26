"""The voice client that readers build themselves really plays a tone.

Every program of the page runs against a small Discord on this computer,
and prints what the page shows. A friend is in the call, opens both
locks, and hears the tone.
"""

import ast
import asyncio
import contextlib
import functools
import importlib
import re
import sys

import aiohttp
import numpy
import pytest

import fake_discord
from phobos import gateway
from phobos import models
from phobos import voice
from project import page_code
from project import pages
from voice import tones

(PAGE,) = [
    page for page in pages.read_all() if page.name.endswith("/build-one.md")
]
PROGRAMS = {
    program.block.title: program.code
    for program in page_code.build(PAGE)
    if program.block.title
}
STEPS = [name for name in PROGRAMS if name != "moon.py"]
GUILD, CHANNEL, MOON, ADA, BEN = 111, 222, 333, 444, 555
ENDPOINT = "voice-1234.discord.media:443"
_connect = aiohttp.ClientSession.ws_connect


@pytest.fixture
def folder(monkeypatch, tmp_path):
    """The folder of a reader who has saved every file of the page."""
    for name, code in PROGRAMS.items():
        tmp_path.joinpath(name).write_text(code, encoding="utf-8")
    song = tmp_path / "song.py"
    short = song.read_text("utf-8").replace("SECONDS = 5", "SECONDS = 1")
    song.write_text(short, encoding="utf-8")
    tones.write_sound(tmp_path / "tone.wav", seconds=1, rate=48_000)
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(tmp_path)
    yield tmp_path
    for name in PROGRAMS:
        sys.modules.pop(name.removesuffix(".py"), None)


@pytest.fixture
async def discord():
    """The Discord that hands out the tickets."""
    async with fake_discord.FakeGateway() as discord:
        discord.ready = {"user": {"id": str(MOON), "username": "moon"}}
        yield discord


@pytest.fixture
async def server(discord, monkeypatch):
    """A voice server. Moon finds it with its ticket."""
    async with fake_discord.FakeVoice(CHANNEL) as server:
        server.heartbeat_interval = 41.25
        monkeypatch.setenv("DISCORD_TOKEN", discord.token)
        monkeypatch.setitem(
            gateway.GatewayClient.__init__.__kwdefaults__, "url", discord.url
        )
        monkeypatch.setattr(
            aiohttp.ClientSession,
            "ws_connect",
            functools.partialmethod(connect_here, server.url),
        )
        async with asyncio.TaskGroup() as jobs:
            doorman = jobs.create_task(let_in(discord, server))
            yield server
            doorman.cancel()


def connect_here(http, home, url, **options):
    """Opens a web socket to this computer and not to Discord."""
    return _connect(http, url.replace(f"wss://{ENDPOINT}", home), **options)


async def let_in(discord, server) -> None:
    """Gives Moon a ticket, or tells it that it has left."""
    await fake_discord.until(lambda: discord.connections, seconds=30)
    for number in range(2):
        await fake_discord.until(
            lambda n=number: len(read_wishes(discord)) > n, seconds=30
        )
        channel = read_wishes(discord)[number]
        place = {
            "guild_id": str(GUILD),
            "channel_id": channel,
            "user_id": str(MOON),
            "session_id": "abc",
        }
        await discord.send("VOICE_STATE_UPDATE", place)
        if channel:
            await discord.send(
                "VOICE_SERVER_UPDATE",
                {
                    "guild_id": str(GUILD),
                    "token": server.token,
                    "endpoint": ENDPOINT,
                },
            )


def read_wishes(discord) -> list[str | None]:
    """Returns the channels that Moon asked for. `None` is a goodbye."""
    opcode = fake_discord.Opcode.UPDATE_VOICE_STATE
    asked = discord.connection.payloads(opcode)
    return [state["channel_id"] for state in asked]


@contextlib.asynccontextmanager
async def friend_listens(server, user=ADA):
    """Lets a friend join the call, and gives you what she hears."""
    heard: list[bytes] = []

    async def listen(call) -> None:
        async for packet in call:
            assert packet.user_id == MOON
            heard.append(packet.opus)

    ticket = voice.VoiceSession(
        guild_id=models.Snowflake(GUILD),
        channel_id=models.Snowflake(CHANNEL),
        user_id=models.Snowflake(user),
        session_id="def",
        token=models.Secret(server.token),
        endpoint=server.url,
    )
    async with voice.VoiceClient(ticket) as call, asyncio.TaskGroup() as jobs:
        ears = jobs.create_task(listen(call))
        yield heard
        ears.cancel()


def read_output(name: str) -> list[str]:
    """Returns the lines that the page shows below a program."""
    titles = [block.title for block in PAGE.blocks]
    below = PAGE.blocks[titles.index(name) + 1 :]
    return simplify(next(b.code for b in below if b.language == "text"))


def simplify(text: str) -> list[str]:
    """Leaves out what is different in each call."""
    text = re.sub(r"\b[0-9a-f]{2}( [0-9a-f]{2})+\b|\d[\d.]*", "#", text)
    # Moon and Ada are equally fast, and one of the two is first.
    text = text.replace("hears ANNOUNCE_COMMIT", "hears WELCOME")
    return text.splitlines()


@pytest.mark.parametrize("name", PROGRAMS)
async def test_a_program_prints_what_the_page_shows(
    server, folder, capsys, name
) -> None:
    if name == "heartbeat.py":
        server.heartbeat_interval = 0.2
    expected = read_output(name)
    text = ""

    def printed() -> list[str]:
        nonlocal text
        text += capsys.readouterr().out
        return simplify(text)

    program = importlib.import_module(name.removesuffix(".py"))
    work = asyncio.ensure_future(program.main())
    friends = contextlib.AsyncExitStack()
    async with friends:
        if "Moon hears CLIENTS_CONNECT" in expected:
            alone = expected.index("Moon hears CLIENTS_CONNECT")
            await fake_discord.until(lambda: len(printed()) >= alone)
            await friends.enter_async_context(friend_listens(server))
        await fake_discord.until(
            lambda: work.done() or len(printed()) >= len(expected), seconds=15
        )
        if name in ("heartbeat.py", "group.py"):
            work.cancel()  # These two run until somebody stops them.
        await asyncio.wait([work], timeout=15)

    if not work.cancelled():
        work.result()
    assert printed()[: len(expected)] == expected
    assert name in ("heartbeat.py", "group.py") or printed() == expected


@pytest.mark.parametrize("name", ["play.py", "moon.py"])
async def test_a_friend_hears_the_tone(server, folder, name) -> None:
    program = importlib.import_module(name.removesuffix(".py"))
    async with friend_listens(server) as heard:
        await asyncio.wait_for(program.main(), 15)
        sent = server.heard_from(MOON)
        await fake_discord.until(lambda: len(heard) == len(sent))

    pauses = len(sent) - 1
    assert 0.019 < (sent[-1].at - sent[0].at) / pauses < 0.04
    sound = numpy.concatenate(tones.hear(heard))[4_800:43_200, 0]
    waves = abs(numpy.fft.rfft(sound * numpy.hanning(len(sound))))
    assert waves.argmax() * 48_000 / len(sound) == pytest.approx(440, abs=2)
    is_silent = [piece == b"\xf8\xff\xfe" for piece in heard[-6:]]
    assert is_silent == [False] + 5 * [name == "moon.py"]


async def test_the_code_changes_with_the_people(
    server, folder, capsys
) -> None:
    program = importlib.import_module("group")
    codes: list[str] = []

    def count_codes() -> int:
        lines = capsys.readouterr().out.splitlines()
        codes.extend(line.split()[-1] for line in lines if "code of" in line)
        return len(codes)

    work = asyncio.ensure_future(program.main())
    async with friend_listens(server):
        await fake_discord.until(lambda: count_codes() == 1, seconds=15)
        async with friend_listens(server, BEN):
            await fake_discord.until(lambda: count_codes() == 2)
        await fake_discord.until(lambda: count_codes() == 3)
    await fake_discord.until(lambda: count_codes() == 4)
    work.cancel()
    await asyncio.wait([work], timeout=15)

    assert codes[-1] == "None"
    assert len(set(codes)) == 4


@pytest.mark.parametrize("reason", ["Ctrl+C", "kick"])
async def test_moon_leaves_the_channel_also_in_the_middle_of_the_song(
    discord, server, folder, reason
) -> None:
    program = importlib.import_module("moon")
    async with friend_listens(server) as heard:
        work = asyncio.ensure_future(program.main())
        await fake_discord.until(lambda: heard, seconds=15)
        if reason == "kick":
            await server.find(MOON).close(4014)
        else:
            work.cancel()  # This is what asyncio does after Ctrl+C.
        await asyncio.wait([work], timeout=15)

    assert work.done()
    if reason == "kick":
        reason = pytest.RaisesExc(ConnectionError, match="Code: 4014")
        with pytest.RaisesGroup(reason, flatten_subgroups=True):
            work.result()
    assert read_wishes(discord) == [str(CHANNEL), None]


def test_the_whole_client_has_nothing_new() -> None:
    """The page says that the reader has seen every line of it."""
    files = "|".join(name.removesuffix(".py") for name in STEPS[1:])
    known = {
        ast.dump(part)
        for program in page_code.build(PAGE)
        if program.block.title != "moon.py"
        for part in ast.parse(
            re.sub(rf"\b({files})\.(?=[A-Za-z])", "", program.block.code)
        ).body
    }
    parts = [
        part
        for part in ast.parse(PROGRAMS["moon.py"]).body
        if isinstance(
            part, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
        )
    ]
    new = [part.name for part in parts if ast.dump(part) not in known]

    assert not new
