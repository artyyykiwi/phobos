"""Whole calls, against a small voice server on this computer."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Iterator
import contextlib
import functools
import gc
import json
import os
import socket
import statistics
import subprocess
import sys
import threading
import time

from aiohttp import test_utils
from aiohttp import web
import davey
import pytest

import fake_discord
from fake_discord import mls
from phobos import errors
from phobos import models
from phobos import voice
from phobos.voice.sound import players

Opcode = fake_discord.VoiceOpcode
BOT, FRIEND, GUEST = 10, 11, 12


@pytest.fixture
async def server() -> AsyncIterator[fake_discord.FakeVoice]:
    async with fake_discord.FakeVoice() as fake:
        yield fake


@pytest.fixture(autouse=True)
def log(caplog) -> Iterator[pytest.LogCaptureFixture]:
    """Collects every line, and checks that none shows the token."""
    caplog.set_level("DEBUG")
    yield caplog
    # `caplog.text` is empty again by now.
    lines = [caplog.handler.format(e) for e in caplog.get_records("call")]
    assert not [line for line in lines if "fake-voice-token" in line]


@pytest.fixture
def quick_goodbye(monkeypatch) -> None:
    """For servers that never answer it."""
    monkeypatch.setattr("phobos.voice.gateway.sockets._CLOSE_SECONDS", 0.2)


@pytest.fixture(autouse=True)
async def nothing_is_left() -> AsyncIterator[None]:
    """Checks that every thread and task of a call has ended."""
    yield
    await fake_discord.until(lambda: not call_threads())
    await fake_discord.until(lambda: len(asyncio.all_tasks()) == 1)


def call_threads() -> list[threading.Thread]:
    return [each for each in threading.enumerate() if "phobos" in each.name]


def join(server, user_id: int, **changes) -> voice.VoiceClient:
    values = {
        "guild_id": models.Snowflake(1),
        "channel_id": models.Snowflake(2),
        "user_id": models.Snowflake(user_id),
        "session_id": f"session-{user_id}",
        "token": models.Secret(server.token),
        "endpoint": server.url,
    }
    return voice.VoiceClient(voice.VoiceSession(**values | changes))


@contextlib.asynccontextmanager
async def two_people(
    server,
) -> AsyncGenerator[tuple[voice.VoiceClient, voice.VoiceClient]]:
    """A call in which both can speak."""
    async with (
        asyncio.timeout(15),
        join(server, BOT) as call,
        join(server, FRIEND) as friend,
    ):
        await call.wait_until_encrypted()
        await friend.wait_until_encrypted()
        yield call, friend


async def song(count: int = 5, name: str = "hum") -> AsyncGenerator[bytes]:
    """Yields what looks like Opus.

    The first byte says how long a frame lasts. With one of the letters
    b, e, f, h, l and x, that is 20 ms.
    """
    for number in range(count):
        yield f"{name} {number}".encode()


async def endless(closed: list[str]) -> AsyncGenerator[bytes]:
    """Sound without an end, as from a radio."""
    try:
        while True:
            yield b"endless"
    finally:
        closed.append("closed")


@contextlib.asynccontextmanager
async def listening(call) -> AsyncGenerator[list[voice.Packet]]:
    """Collects what somebody hears."""
    heard: list[voice.Packet] = []

    async def listen() -> None:
        async for packet in call:
            heard.append(packet)

    task = asyncio.create_task(listen())
    try:
        yield heard
    finally:
        task.cancel()
        await asyncio.wait([task])


def sounds(heard: list[voice.Packet]) -> list[bytes]:
    """Leaves out the silence after each sound."""
    return [
        packet.opus for packet in heard if packet.opus != fake_discord.SILENCE
    ]


async def beats(caller: fake_discord.FakeCaller, count: int) -> None:
    """Waits for some heartbeats, to give wrong things time to happen."""
    wanted = len(caller.payloads(Opcode.HEARTBEAT)) + count
    await fake_discord.until(
        lambda: len(caller.payloads(Opcode.HEARTBEAT)) >= wanted
    )


def test_voice_loads_no_gateway_no_rest_and_no_bot():
    program = "import sys, phobos.voice; print(*sys.modules)"
    result = subprocess.run(
        [sys.executable, "-c", program],
        env=os.environ | {"PYTHONPATH": "src"},
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )

    loaded = {
        name.split(".")[1]
        for name in result.stdout.split()
        if name.startswith("phobos.")
    }
    assert loaded == {"errors", "events", "models", "permissions", "voice"}


@pytest.mark.parametrize("package", ["davey", "nacl"])
def test_a_missing_package_names_the_extra(package):
    program = (
        f"import sys; sys.modules[{package!r}] = None; import phobos.voice"
    )
    result = subprocess.run(
        [sys.executable, "-c", program],
        env=os.environ | {"PYTHONPATH": "src"},
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert f"needs the package {package.replace('nacl', 'pynacl')}." in (
        result.stderr
    )
    assert "extra `voice`" in " ".join(result.stderr.split())


# What everyone wants from a call.


@pytest.mark.parametrize(
    "mode", ["aead_aes256_gcm_rtpsize", "aead_xchacha20_poly1305_rtpsize"]
)
async def test_two_callers_hear_each_other_and_the_server_cannot(server, mode):
    server.modes = ["something_newer", mode]
    async with (
        two_people(server) as (call, friend),
        listening(call) as from_friend,
        listening(friend) as from_bot,
    ):
        await asyncio.gather(
            call.play(song(name="bot")), friend.play(song(name="friend"))
        )
        await fake_discord.until(lambda: len(sounds(from_friend)) == 5)
        await fake_discord.until(lambda: len(sounds(from_bot)) == 5)

    assert sounds(from_bot) == [b"bot %d" % number for number in range(5)]
    assert sounds(from_friend) == [
        b"friend %d" % number for number in range(5)
    ]
    assert {packet.user_id for packet in from_bot} == {BOT}
    assert {packet.user_id for packet in from_friend} == {FRIEND}
    # The fake also refuses every sound that lacks Discord's mark.
    assert not [
        sound
        for sound in server.sounds
        if b"bot" in sound.payload or b"friend" in sound.payload
    ]


async def test_nothing_is_sent_before_everyone_uses_the_keys(server):
    # davey says `ready` as soon as it knows the keys. They count only
    # when Discord says so, and `can_encrypt` knows that.
    server.first_transition = 7
    server.starts_transitions = False
    server.heartbeat_interval = 0.05
    async with join(server, BOT) as call, join(server, FRIEND) as friend:
        music = asyncio.create_task(call.play(song()))
        for user_id in (BOT, FRIEND):
            await fake_discord.until(
                lambda user_id=user_id: (
                    len(server.callers) == 2
                    and all(caller.identify for caller in server.callers)
                    and server.find(user_id).payloads(Opcode.TRANSITION_READY)
                )
            )
        await beats(server.find(BOT), 5)
        assert not server.sounds

        async with listening(friend) as heard:
            await server.start_transitions()
            await music
            await fake_discord.until(lambda: len(sounds(heard)) == 5)


async def test_even_a_hasty_player_sends_nothing_without_keys(
    server, monkeypatch
):
    # The last check is right before the line, whatever happens above.
    real = players.TrackPlayer.__init__

    def prepare(self, tracks, **named) -> None:
        always = asyncio.Event()
        always.set()
        real(self, tracks, **named | {"keys": always})

    monkeypatch.setattr(players.TrackPlayer, "__init__", prepare)
    async with join(server, BOT) as call:
        await asyncio.wait_for(call.play(song()), 5)
        assert not server.sounds


async def test_a_sound_that_is_faster_than_its_name_is_kept(server):
    server.names_speakers = False
    async with (
        two_people(server) as (call, friend),
        listening(friend) as heard,
    ):
        await call.play(song())
        assert not heard

        await server.name_speakers()
        await fake_discord.until(lambda: len(heard) == 10)

    assert sounds(heard) == [b"hum %d" % number for number in range(5)]


async def test_a_packet_knows_its_place_in_the_sound(server):
    async with (
        two_people(server) as (call, friend),
        listening(friend) as heard,
    ):
        for _ in range(2):
            await call.play(song(3))
        await fake_discord.until(lambda: len(heard) == 16)

    assert [packet.number for packet in heard] == [*range(16)]
    assert [packet.moment for packet in heard] == [*range(0, 16 * 960, 960)]


async def test_a_loop_shows_what_is_lost_and_keeps_the_order_of_arrival(
    server,
):
    # Packet 65,534 is late, 1 is lost, and then comes a pause.
    places = [
        (65_533, 0),
        (65_535, 1_920),
        (65_534, 960),
        (0, 2_880),
        (2, 48_000),
    ]
    async with two_people(server) as (_, friend), listening(friend) as heard:
        listener, ssrc = server.find(FRIEND), server.find(BOT).ssrc
        name = {"ssrc": ssrc, "user_id": str(BOT), "speaking": 1}
        await listener.send(Opcode.SPEAKING, name)
        for number, moment in places:
            server.send_sound(
                listener,
                ssrc,
                fake_discord.SILENCE,
                number=number,
                moment=moment,
            )
        await fake_discord.until(lambda: len(heard) == len(places))

    assert [(packet.number, packet.moment) for packet in heard] == places


async def test_a_loop_hears_only_what_is_said_after_its_start(server):
    # People say private things before they know that a bot listens.
    async with (
        two_people(server) as (call, friend),
        listening(call) as all_the_time,
    ):
        await friend.play(song(name="hidden"))
        await fake_discord.until(lambda: len(all_the_time) == 10)
        async with listening(call) as heard:
            await friend.play(song(name="heard"))
            await fake_discord.until(lambda: len(all_the_time) == 20)

    assert sounds(heard) == [b"heard %d" % number for number in range(5)]


async def test_frames_leave_every_20_ms_and_never_drift(server):
    async with two_people(server) as (call, _):
        await call.play(song(60))

    late = [
        sound.at - number * 0.02 for number, sound in enumerate(server.sounds)
    ]
    # The best of ten is not disturbed by other programs.
    drift = abs(min(late[-10:]) - min(late[:10]))
    assert drift < 0.005 + 2 * fake_discord.TICK


@pytest.mark.parametrize("work", ["wait", "calculate"])
async def test_a_bot_that_is_busy_for_200_ms_makes_no_long_gap(server, work):
    busy: list[tuple[float, float]] = []

    def block() -> None:
        start = time.monotonic()
        if work == "wait":
            time.sleep(0.2)
        while time.monotonic() < start + 0.2:
            pass
        busy.append((start, time.monotonic()))

    async def bot() -> None:
        async with join(server, BOT) as call:
            music = asyncio.create_task(call.play(endless([])))
            await fake_discord.until(lambda: len(server.sounds) > 5)
            for _ in range(5):
                block()
                await asyncio.sleep(0.05)
            music.cancel()

    # The bot blocks only its own loop, so the server can look at a clock.
    async with join(server, FRIEND):
        await asyncio.to_thread(asyncio.run, bot())

    gaps = []
    for start, end in busy:
        times = [
            sound.at
            for sound in server.sounds
            if start < sound.at < end and sound.payload != fake_discord.SILENCE
        ]
        both = zip([start, *times], [*times, end], strict=True)
        gaps.append(max(after - before for before, after in both))
    assert statistics.median(gaps) < 0.1


async def test_cancelling_play_ends_the_sound_cleanly(server):
    closed: list[str] = []
    async with (
        two_people(server) as (call, friend),
        listening(friend) as heard,
    ):
        music = asyncio.create_task(call.play(endless(closed)))
        await fake_discord.until(lambda: len(heard) > 3)
        count = len(server.sounds)
        music.cancel()
        await asyncio.wait([music])

        assert music.cancelled()
        assert closed == ["closed"]
        caller = server.find(BOT)
        await fake_discord.until(
            lambda: (
                (caller.payloads(Opcode.SPEAKING) or [{}])[-1]["speaking"] == 0
            )
        )
        before = len(server.sounds)
        assert before < count + 20  # It does not play what it has left.
        ending = [sound.payload for sound in server.sounds[-6:]]
        assert ending[1:] == [fake_discord.SILENCE] * 5
        assert ending[0] != fake_discord.SILENCE

        await call.play(song(3))
        assert len(server.sounds) == before + 8


# People come and go.


async def test_the_call_knows_who_is_there(server):
    async with join(server, BOT) as call:
        assert call.members == frozenset()
        async with join(server, FRIEND), join(server, GUEST):
            await fake_discord.until(lambda: call.members == {FRIEND, GUEST})
            everyone = {"user_ids": [str(BOT), str(FRIEND), "13"]}
            await server.find(BOT).send(Opcode.CLIENTS_CONNECT, everyone)
            await fake_discord.until(lambda: 13 in call.members)
            assert call.members == {FRIEND, GUEST, 13}
            await server.find(BOT).send(
                Opcode.CLIENT_DISCONNECT, {"user_id": "13"}
            )
        await fake_discord.until(lambda: call.members == frozenset())


async def test_a_third_person_hears_the_rest_of_the_song(server):
    async with (
        two_people(server) as (call, friend),
        listening(friend) as by_friend,
    ):
        music = asyncio.create_task(call.play(endless([])))
        await fake_discord.until(lambda: len(by_friend) > 3)
        async with (
            join(server, GUEST) as guest,
            listening(guest) as by_guest,
        ):
            await fake_discord.until(lambda: len(by_guest) > 3)
            await asyncio.wait_for(guest.wait_until_encrypted(), 5)
            await guest.play(song(2, "hello"))
            await fake_discord.until(
                lambda: b"hello 1" in sounds(by_friend[-40:])
            )
        await fake_discord.until(lambda: call.members == {FRIEND})
        count = len(by_friend)
        await fake_discord.until(lambda: len(by_friend) > count + 20)
        music.cancel()

    # The group changed twice, and the friend missed nothing.
    from_bot = [each for each in by_friend if each.user_id == BOT]
    assert len(from_bot) >= len(server.heard_from(BOT)) - 1


async def test_a_song_waits_while_the_bot_is_alone(server):
    server.heartbeat_interval = 0.05
    async with join(server, BOT) as call:
        music = asyncio.create_task(call.play(song(40)))
        async with join(server, FRIEND) as friend, listening(friend) as first:
            await fake_discord.until(lambda: len(first) > 3)
        await fake_discord.until(lambda: not call.members)
        await beats(server.find(BOT), 5)
        count = len(server.sounds)
        await beats(server.find(BOT), 3)
        assert len(server.sounds) == count < 40
        assert not music.done()
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(call.wait_until_encrypted(), 0.01)

        async with join(server, FRIEND) as friend, listening(friend) as rest:
            await music
            await fake_discord.until(lambda: b"hum 39" in sounds(rest))

    assert len(server.sounds) == 45  # Nothing was thrown away.


async def test_no_sound_leaves_while_discord_turns_the_encryption_off(
    server, log
):
    server.heartbeat_interval = 0.05
    async with (
        two_people(server) as (call, friend),
        listening(friend) as heard,
    ):
        music = asyncio.create_task(call.play(endless([])))
        await fake_discord.until(lambda: len(heard) > 3)
        await server.downgrade()
        await fake_discord.until(
            lambda: "no sound until it is on again" in log.text
        )
        await beats(server.find(BOT), 5)
        count = len(server.sounds)
        server.send_sound(server.find(FRIEND), server.find(BOT).ssrc, b"open")
        await beats(server.find(BOT), 3)
        assert len(server.sounds) == count

        await server.upgrade()
        await fake_discord.until(lambda: len(server.sounds) > count + 5)
        music.cancel()

    assert b"open" not in sounds(heard)


async def test_everyone_in_the_call_reads_the_same_privacy_code(server):
    async with join(server, BOT) as call:
        await fake_discord.until(lambda: server.callers)
        assert call.privacy_code is None
        async with join(server, FRIEND) as friend:
            await asyncio.wait_for(call.wait_until_encrypted(), 5)
            await asyncio.wait_for(friend.wait_until_encrypted(), 5)
            first = call.privacy_code
            assert first is not None
            assert first == friend.privacy_code
            async with join(server, GUEST) as guest:
                await asyncio.wait_for(guest.wait_until_encrypted(), 5)
                await fake_discord.until(
                    lambda: (
                        first != call.privacy_code == friend.privacy_code
                        and call.privacy_code == guest.privacy_code
                    )
                )
                second = call.privacy_code
            await fake_discord.until(
                lambda: call.privacy_code not in {None, first, second}
            )
        # Nobody shares a key with somebody who is alone.
        await fake_discord.until(lambda: call.privacy_code is None)


async def test_the_privacy_code_is_gone_after_the_call(server):
    async with two_people(server) as (call, friend):
        assert call.privacy_code is not None

    assert call.privacy_code is None
    assert friend.privacy_code is None


async def test_a_new_version_for_the_same_group_goes_on_without_a_break(
    server,
):
    async with (
        two_people(server) as (call, friend),
        join(server, GUEST) as guest,
        listening(friend) as heard,
    ):
        await asyncio.wait_for(guest.wait_until_encrypted(), 5)
        music = asyncio.create_task(call.play(endless([])))
        await fake_discord.until(lambda: len(heard) > 3)
        ready = {"transition_id": await server.announce_version()}
        await fake_discord.until(
            lambda: all(
                ready in caller.payloads(Opcode.TRANSITION_READY)
                for caller in server.callers
            )
        )
        count = len(heard)
        await fake_discord.until(lambda: len(heard) > count + 5)
        music.cancel()

    numbers = [packet.number for packet in heard]
    assert numbers == [*range(numbers[0], numbers[0] + len(numbers))]


async def test_a_lost_group_is_joined_again(server):
    async with (
        two_people(server) as (call, friend),
        listening(friend) as heard,
    ):
        caller = server.find(FRIEND)
        await caller.send(Opcode.WELCOME, b"\0\x09nonsense")
        await fake_discord.until(
            lambda: caller.payloads(Opcode.INVALID_COMMIT_WELCOME)
        )
        await fake_discord.until(lambda: server.group.epoch == 2)
        await call.play(song())
        await fake_discord.until(lambda: len(sounds(heard)) == 5)

    ready = caller.payloads(Opcode.INVALID_COMMIT_WELCOME)
    assert ready == [{"transition_id": 9}]


async def test_a_stranger_is_not_let_in(server, log):
    async with two_people(server):
        caller = server.find(BOT)
        # Discord never said that this person joined.
        package = davey.DaveSession(1, 666, 2).get_serialized_key_package()
        stranger = server.group.add(666, package)
        raw = b"\0" + mls.vector(stranger.message)
        await caller.send(Opcode.PROPOSALS, raw)
        await fake_discord.until(lambda: "UnexpectedUser" in log.text)

    for commit in caller.payloads(Opcode.COMMIT_WELCOME):
        assert stranger.reference not in mls.Commit(commit).references


async def test_a_number_can_get_a_new_owner(server):
    async with (
        two_people(server) as (call, friend),
        listening(friend) as heard,
    ):
        await call.play(song())
        await fake_discord.until(lambda: len(heard) == 10)
        server.names_speakers = False
        gone = {"user_id": str(BOT)}
        await server.find(FRIEND).send(Opcode.CLIENT_DISCONNECT, gone)
        await fake_discord.until(lambda: not friend.members)
        await call.play(song())
        assert len(heard) == 10

        await server.name_speakers()
        await fake_discord.until(lambda: len(heard) == 20)


# Things that go wrong.


@pytest.mark.parametrize("code", [4006, 4011, 4014, 4015, 4022, 4999])
async def test_a_close_code_reaches_everyone_who_waits(server, code):
    async with two_people(server) as (call, _):
        async with join(server, GUEST) as lonely:
            waiting = [
                asyncio.create_task(call.play(endless([]))),
                asyncio.create_task(anext(aiter(call))),
                asyncio.create_task(lonely.wait_until_encrypted()),
            ]
            await fake_discord.until(lambda: len(server.sounds) > 3)
            waiting.pop().cancel()
            caller = server.find(BOT)
            await caller.close(code)
            await asyncio.wait(waiting, timeout=5)
            for task in waiting:
                with pytest.raises(errors.VoiceClosedError) as caught:
                    task.result()
                assert caught.value.code == code
                assert str(code) in str(caught.value)
            await fake_discord.until(lambda: caller.close_code == 1000)
        with pytest.raises(errors.VoiceClosedError):
            await call.wait_until_encrypted()
        with pytest.raises(errors.VoiceClosedError):
            await call.play(song())


@pytest.mark.parametrize("mistake", [ZeroDivisionError, SystemError])
async def test_a_mistake_inside_phobos_reaches_the_user(
    server, monkeypatch, log, mistake
):
    async def fail(_: object) -> None:
        raise mistake

    monkeypatch.setattr("phobos.voice.connection.Connection.run", fail)
    async with join(server, BOT) as call:
        with pytest.raises(mistake):
            await asyncio.wait_for(anext(aiter(call)), 5)
    assert "Traceback" in log.text


async def test_even_a_crashed_thread_does_not_hang_the_program(
    server, monkeypatch
):
    class CrashError(BaseException):
        """What a package written in Rust raises when it fails."""

    async def crash(_: object) -> None:
        raise CrashError

    crashes: list[threading.ExceptHookArgs] = []
    monkeypatch.setattr(threading, "excepthook", crashes.append)
    monkeypatch.setattr("phobos.voice.connection.Connection.run", crash)
    async with join(server, BOT) as call:
        with pytest.raises(errors.VoiceClosedError, match="thread stopped"):
            await asyncio.wait_for(anext(aiter(call)), 5)
    assert [each.exc_type for each in crashes] == [CrashError]


async def test_a_cut_line_ends_the_call(server):
    async with two_people(server) as (call, _):
        server.find(BOT).drop()
        with pytest.raises(errors.VoiceClosedError, match="network") as caught:
            await asyncio.wait_for(call.play(endless([])), 5)

    assert caught.value.code is None


async def test_what_a_loop_heard_before_the_end_is_not_lost(server):
    async with two_people(server) as (call, friend):
        slow_loop = aiter(friend)
        await call.play(song(3))
        await server.find(FRIEND).close(4014)
        with pytest.raises(errors.VoiceClosedError):
            await friend.play(endless([]))
        heard = []
        with pytest.raises(errors.VoiceClosedError):
            async for packet in slow_loop:
                heard.append(packet)

    assert len(sounds(heard)) == 3


async def test_a_missing_answer_to_a_heartbeat_ends_the_call(server):
    server.heartbeat_interval = 0.05
    server.answers_heartbeats = False
    async with join(server, BOT) as call:
        with pytest.raises(errors.VoiceClosedError, match="heartbeat"):
            await asyncio.wait_for(anext(aiter(call)), 5)


async def test_heartbeats_name_the_last_frame_that_arrived(server):
    server.heartbeat_interval = 0.05
    async with two_people(server):
        caller = server.find(BOT)
        await caller.send(Opcode.SPEAKING, {"ssrc": 5, "speaking": 0})
        newest = caller.sequence
        await beats(caller, 3)
        assert caller.payloads(Opcode.HEARTBEAT)[-1]["seq_ack"] == newest
        assert caller.is_open


async def test_a_refused_token_is_explained(server):
    async with join(server, BOT, token=models.Secret("wrong")) as call:
        with pytest.raises(errors.VoiceClosedError, match="token") as caught:
            await asyncio.wait_for(call.wait_until_encrypted(), 5)

    assert caught.value.code == 4004


async def test_a_lost_answer_about_the_address_is_asked_for_again(
    server, monkeypatch
):
    monkeypatch.setattr("phobos.voice.sound.lines._TRY_SECONDS", 0.05)
    server.lost_discoveries = 3
    async with two_people(server):
        assert server.lost_discoveries == 0


async def test_a_silent_bot_keeps_its_line_open(server, monkeypatch):
    monkeypatch.setattr("phobos.voice.sound.lines._KEEP_OPEN_SECONDS", 0.01)
    async with two_people(server):
        await fake_discord.until(lambda: server.find(BOT).reminders > 5)


async def test_a_firewall_is_explained(server, monkeypatch):
    monkeypatch.setattr("phobos.voice.sound.lines._TRY_SECONDS", 0.01)
    server.lost_discoveries = 1000
    async with join(server, BOT) as call:
        with pytest.raises(errors.VoiceClosedError, match="firewall"):
            await asyncio.wait_for(call.wait_until_encrypted(), 5)


@pytest.mark.usefixtures("quick_goodbye")
async def test_a_server_that_says_nothing_ends_the_call(server, monkeypatch):
    monkeypatch.setattr("phobos.voice.connection._JOIN_SECONDS", 0.1)
    server.is_silent = True
    async with join(server, BOT) as call:
        with pytest.raises(errors.VoiceClosedError, match=r"longer than 0\.1"):
            await asyncio.wait_for(anext(aiter(call)), 5)


async def test_a_server_that_only_accepts_ends_the_call(server, monkeypatch):
    monkeypatch.setattr("phobos.voice.gateway.sockets._OPEN_SECONDS", 0.1)

    async def stay_silent(reader, writer) -> None:
        await reader.read()
        writer.close()

    async with await asyncio.start_server(stay_silent, "127.0.0.1") as mute:
        port = mute.sockets[0].getsockname()[1]
        async with join(
            server, BOT, endpoint=f"ws://127.0.0.1:{port}"
        ) as call:
            with pytest.raises(errors.VoiceClosedError, match=r"within 0\.1"):
                await asyncio.wait_for(anext(aiter(call)), 5)


async def test_a_redirect_is_not_followed(server):
    # The other server would get the token of the call.
    async def answer(request: web.Request) -> web.Response:
        there = server.url.replace("ws://", "http://")
        moved = web.StreamResponse(status=302, headers={"Location": there})
        await moved.prepare(request)
        # The rest never comes, so only the client can end this.
        await asyncio.Event().wait()
        return moved

    app = web.Application()
    app.router.add_get("/", answer)
    async with (
        test_utils.TestServer(app) as moved,
        join(server, BOT, endpoint=f"ws://127.0.0.1:{moved.port}") as call,
    ):
        with pytest.raises(errors.VoiceClosedError) as caught:
            await asyncio.wait_for(anext(aiter(call)), 5)

    assert str(caught.value).startswith(
        "The call is over. The voice server points to another address (status "
        "302)"
    )
    assert server.callers == []


async def test_a_call_may_last_longer_than_joining(server, monkeypatch):
    monkeypatch.setattr("phobos.voice.connection._JOIN_SECONDS", 1)
    async with two_people(server) as (call, _):
        joined = time.monotonic()
        await fake_discord.until(lambda: time.monotonic() > joined + 1.1)
        await call.play(song())


async def test_an_encryption_newer_than_davey_ends_the_call(server):
    server.version = 2
    async with join(server, BOT) as call:
        with pytest.raises(errors.VoiceClosedError, match="Update davey"):
            await asyncio.wait_for(call.wait_until_encrypted(), 5)


async def test_an_unknown_way_to_encrypt_the_line_ends_the_call(server):
    server.modes = ["xsalsa20_poly1305"]
    async with join(server, BOT) as call:
        with pytest.raises(errors.VoiceClosedError, match="xsalsa20_poly1305"):
            await asyncio.wait_for(anext(aiter(call)), 5)


@pytest.mark.parametrize(
    "endpoint", ["127.0.0.1:1", "ws://127.0.0.1:1", "ws://[broken", ""]
)
async def test_an_address_without_an_answer_ends_the_call(server, endpoint):
    async with join(server, BOT, endpoint=endpoint) as call:
        with pytest.raises(errors.VoiceClosedError, match="Could not connect"):
            await asyncio.wait_for(anext(aiter(call)), 5)


async def test_nonsense_from_the_server_does_not_end_the_call(server):
    async with (
        two_people(server) as (call, friend),
        listening(friend) as heard,
    ):
        caller = server.find(FRIEND)
        await caller.send(99, {"new": True})
        await caller.send(Opcode.HELLO, {"heartbeat_interval": 1})
        again = {"ssrc": 1, "ip": "127.0.0.1", "port": 1, "modes": []}
        await caller.send(Opcode.READY, again)
        await caller.send(Opcode.SPEAKING, {"ssrc": "x", "user_id": []})
        await caller.send(Opcode.SPEAKING, {"ssrc": 3})
        await caller.send(Opcode.CLIENTS_CONNECT, None)
        await caller.send(Opcode.PROPOSALS, b"\0nonsense")
        await caller.send(Opcode.PROPOSALS, b"")
        await caller.send(Opcode.EXTERNAL_SENDER, b"nonsense")
        await caller.send(
            Opcode.PREPARE_TRANSITION,
            {"transition_id": 2**70, "protocol_version": 1},
        )
        for size in (0, 1, 11, 12, 13, 28, 74, 200):
            for head in (b"", b"\x80\x78", b"\xbf\x78", b"\x81\xc9"):
                server.send_datagram(caller, head + os.urandom(size))
        await call.play(song())
        await fake_discord.until(lambda: len(sounds(heard)) == 5)


def ready(ssrc: int, port: int) -> str:
    place = {"ssrc": ssrc, "ip": "127.0.0.1", "port": port, "modes": []}
    return json.dumps({"op": Opcode.READY, "d": place})


@pytest.mark.parametrize(
    "text",
    [
        "nonsense",
        "[]",
        '{"op": 2, "d": {}}',
        ready(ssrc=-1, port=9),
        ready(ssrc=2**32, port=9),
        ready(ssrc=1, port=-1),
        ready(ssrc=1, port=2**16),
    ],
)
async def test_an_unreadable_frame_ends_the_call(server, text):
    async with join(server, BOT) as call:
        await fake_discord.until(lambda: server.callers)
        await server.callers[0].send_text(text)
        with pytest.raises(errors.VoiceClosedError, match="unreadable"):
            await asyncio.wait_for(anext(aiter(call)), 5)


async def test_a_frame_that_is_far_too_long_ends_the_call(server):
    async with join(server, BOT) as call:
        await fake_discord.until(lambda: server.callers)
        with contextlib.suppress(ConnectionError):  # It hangs up at once.
            await server.callers[0].send_text("x" * 5_000_000)
        with pytest.raises(errors.VoiceClosedError, match="data was broken"):
            await asyncio.wait_for(anext(aiter(call)), 5)


async def test_a_broken_source_raises_and_the_call_goes_on(server):
    async def broken() -> AsyncGenerator[bytes]:
        yield b"high"
        raise ZeroDivisionError

    async def text() -> AsyncGenerator[str]:
        yield "no bytes"

    async with (
        two_people(server) as (call, friend),
        listening(friend) as heard,
    ):
        with pytest.raises(ZeroDivisionError):
            await call.play(broken())
        with pytest.raises(TypeError):
            await call.play(text())
        await call.play(song())
        await fake_discord.until(lambda: len(sounds(heard)) >= 5)


async def test_a_slow_source_leaves_silence_and_goes_on(server):
    async def slow() -> AsyncGenerator[bytes]:
        yield b"high"
        await fake_discord.until(lambda: len(server.sounds) == 6)
        yield b"low"

    async with two_people(server) as (call, _):
        await call.play(slow())

    is_silent = [
        sound.payload == fake_discord.SILENCE for sound in server.sounds
    ]
    assert is_silent == [False, *[True] * 5] * 2


async def test_after_a_break_the_sound_does_not_hurry(server):
    async def radio() -> AsyncGenerator[bytes]:
        yield b"high"
        await fake_discord.until(lambda: len(server.sounds) == 6)
        start = time.monotonic()
        await fake_discord.until(lambda: time.monotonic() > start + 0.5)
        for _ in range(10):
            yield b"low"

    async with two_people(server) as (call, _):
        await call.play(radio())

    times = [sound.at for sound in server.sounds if b"\xfa" in sound.payload]
    assert times[-1] - times[1] > 0.1  # All at once takes a few ms.


# Coming and leaving.


async def test_a_client_works_once_and_only_inside_async_with(server):
    call = join(server, BOT)

    async def listen() -> None:
        async for _ in call:
            pass

    async def play() -> None:
        await call.play(song())

    for use in (call.wait_until_encrypted, listen, play):
        with pytest.raises(errors.NotConnectedError):
            await use()
    async with call:
        pass
    for use in (call.wait_until_encrypted, listen, play):
        with pytest.raises(errors.NotConnectedError):
            await use()
    with pytest.raises(errors.AlreadyUsedError):
        await call.__aenter__()


async def test_only_one_sound_plays_at_a_time(server):
    async with two_people(server) as (call, _):
        music = asyncio.create_task(call.play(song(10)))
        await fake_discord.until(lambda: server.sounds)
        with pytest.raises(errors.AlreadyUsedError, match="plays something"):
            await call.play(song())
        await music


async def test_leaving_says_goodbye_and_ends_what_still_waits(server):
    async with two_people(server) as (call, _):
        closed: list[str] = []
        waiting = [
            asyncio.create_task(call.play(endless(closed))),
            asyncio.create_task(anext(aiter(call))),
        ]
        await fake_discord.until(lambda: len(server.sounds) > 3)
        caller = server.find(BOT)

    await asyncio.wait(waiting, timeout=5)
    for task in waiting:
        with pytest.raises(errors.NotConnectedError):
            task.result()
    assert closed == ["closed"]
    assert caller.close_code == 1000


async def test_leaving_at_any_moment_leaves_nothing_behind(server):
    for step in range(20):
        async with join(server, BOT) as call:
            music = asyncio.create_task(call.play(song()))
            await asyncio.sleep(step / 1000)
        await asyncio.wait([music])
        assert not call_threads()
        with pytest.raises(errors.NotConnectedError):
            music.result()


async def test_a_cancel_from_outside_ends_the_call(server):
    async def program() -> None:
        async with join(server, BOT) as call:
            async for _ in call:
                pass

    for step in range(10):
        task = asyncio.create_task(program())
        await asyncio.sleep(step / 500)
        task.cancel()
        await asyncio.wait([task], timeout=5)
        assert task.cancelled()


@pytest.mark.usefixtures("quick_goodbye")
async def test_leaving_never_hangs_on_a_dead_server(server):
    server.is_silent = True
    async with join(server, BOT):
        await until_greeted(server)
        start = time.monotonic()

    assert time.monotonic() - start < 2
    assert server.callers[0].close_code == 1000


@pytest.mark.filterwarnings("error")
async def test_a_cancel_cuts_the_goodbye_short(server, monkeypatch):
    monkeypatch.setattr("phobos.voice.gateway.sockets._CLOSE_SECONDS", 30)
    server.is_silent = True

    async def program() -> None:
        async with join(server, BOT):
            await until_greeted(server)

    task = asyncio.create_task(program())
    await until_greeted(server)
    await fake_discord.until(lambda: server.callers[0].close_code)
    assert not task.done()
    task.cancel()
    await asyncio.wait([task], timeout=5)
    assert task.cancelled()
    await fake_discord.until(lambda: not call_threads())
    gc.collect()  # Python warns about a connection that is still open.


async def until_greeted(server) -> None:
    await fake_discord.until(
        lambda: server.callers and server.callers[0].payloads(Opcode.IDENTIFY)
    )


async def test_leaving_does_not_wait_for_a_name_server(server, monkeypatch):
    asked, release = threading.Event(), threading.Event()
    real = socket.getaddrinfo

    def slow(host, *more, **named):
        if host != "slow.example":
            return real(host, *more, **named)
        asked.set()
        release.wait(10)
        raise socket.gaierror

    monkeypatch.setattr(socket, "getaddrinfo", slow)
    async with join(server, BOT, endpoint="slow.example:443"):
        await asyncio.to_thread(functools.partial(asked.wait, 5))
        start = time.monotonic()
    assert time.monotonic() - start < 1
    release.set()
