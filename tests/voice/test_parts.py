"""The pieces of a call that need no network."""

import asyncio
import itertools
import json
import os
import re
import sys

import davey
from nacl import bindings
import pytest

import fake_discord
from fake_discord import mls
from phobos import errors
from phobos import events
from phobos import models
from phobos import voice
from phobos.voice import connection
from phobos.voice import sessions as sessions_lib
from phobos.voice import threads
from phobos.voice import views
from phobos.voice.encryption import ciphers
from phobos.voice.encryption import groups
from phobos.voice.gateway import frames
from phobos.voice.gateway import sockets
from phobos.voice.sound import lines
from phobos.voice.sound import packets
from phobos.voice.sound import players
from phobos.voice.sound import speakers

AES = "aead_aes256_gcm_rtpsize"
XCHACHA = "aead_xchacha20_poly1305_rtpsize"
KEY = bytes(range(32))
BOT, FRIEND = 10, 11


def state(channel: int | None = 2, **changes) -> events.Event:
    data = {
        "guild_id": "1",
        "channel_id": channel and str(channel),
        "user_id": str(BOT),
        "session_id": "abc",
    }
    return events.decode(
        "VOICE_STATE_UPDATE", json.dumps(data | changes).encode()
    )


def server(name: str | None = "one", guild: int = 1) -> events.Event:
    data = {"guild_id": str(guild), "token": "secret", "endpoint": name}
    return events.decode("VOICE_SERVER_UPDATE", json.dumps(data).encode())


def sessions(*given: events.Event) -> list[tuple[int, str] | None]:
    """Feeds events, and returns the channel and server after each."""
    handshake = voice.Handshake(user_id=BOT, guild_id=1)
    results = [handshake.feed(event) for event in given]
    return [each and (each.channel_id, each.endpoint) for each in results]


# The handshake.


@pytest.mark.parametrize("order", [1, -1])
def test_two_events_in_any_order_make_a_session(order):
    first, second = [state(), server("rotterdam1.discord.media:443")][::order]
    handshake = voice.Handshake(user_id=BOT, guild_id=1)

    assert handshake.feed(first) is None
    session = handshake.feed(second)

    assert session == voice.VoiceSession(
        guild_id=models.Snowflake(1),
        channel_id=models.Snowflake(2),
        user_id=models.Snowflake(BOT),
        session_id="abc",
        token=models.Secret("secret"),
        endpoint="rotterdam1.discord.media:443",
    )
    assert session.url == "wss://rotterdam1.discord.media:443"
    assert "secret" not in repr(session)


def test_a_state_without_a_session_starts_no_call():
    assert sessions(state(session_id=""), server("one")) == [None, None]


def test_events_about_others_change_nothing():
    others = [
        state(7, user_id="5"),
        state(7, guild_id="5"),
        server("seven", guild=5),
        events.decode("RESUMED", b"{}"),
    ]
    nothing = [None] * len(others)

    fed = [*others, state(), *others, server(), *others, server("two")]
    assert sessions(*fed) == [
        *(*nothing, None),
        *(*nothing, (2, "one")),
        *(*nothing, (2, "two")),
    ]


def test_a_muted_bot_stays_in_its_call():
    muted = state(self_mute=True)

    assert sessions(state(), server(), muted) == [None, (2, "one"), None]


def test_a_move_makes_a_new_session_in_any_order():
    joined = [state(), server("one")]

    assert sessions(*joined, state(3), server("two"))[2:] == [
        None,
        (3, "two"),
    ]
    # Here the first answer still names the old channel. It is over soon.
    assert sessions(*joined, server("two"), state(3), state(4))[2:] == [
        (2, "two"),
        (3, "two"),
        None,
    ]


def test_each_move_needs_its_own_server():
    joined = [state(), server("one"), state(3), server("two")]

    assert sessions(*joined, state(4), server("three"))[4:] == [
        None,
        (4, "three"),
    ]


def test_a_move_long_after_a_new_voice_server_waits_for_its_own(monkeypatch):
    # The token of the second server is used up. A session with it would
    # end with 4004.
    monkeypatch.setattr(sessions_lib, "_MOVE_SECONDS", 0)
    joined = [state(), server("one"), server("two")]

    assert sessions(*joined, state(3), server("three"))[2:] == [
        (2, "two"),
        None,
        (3, "three"),
    ]


def test_a_new_voice_server_makes_a_new_session():
    joined = [state(), server("one")]

    assert sessions(*joined, server("two"))[-1] == (2, "two")
    # First Discord has none, then a new one, and then the bot is moved.
    searched = [server(None), server("two"), state(3)]
    assert sessions(*joined, *searched)[2:] == [None, (2, "two"), None]


def test_leaving_forgets_everything():
    left = [state(), server("one"), state(None)]

    assert sessions(*left, state())[2:] == [None, None]
    assert sessions(*left, server("two"), state())[2:] == [
        None,
        None,
        (2, "two"),
    ]


# Frames.


def test_commands_look_like_discords_examples():
    identify = frames.Identify(
        server_id=models.Snowflake(41771983423143937),
        user_id=models.Snowflake(104694319306248192),
        session_id="my_session_id",
        token=models.Secret("my_token"),
        max_dave_protocol_version=1,
    )
    beat = frames.Heartbeat(nonce=1501184119561, sequence=10)

    assert json.loads(frames.encode(identify)) == {
        "op": 0,
        "d": {
            "server_id": "41771983423143937",
            "user_id": "104694319306248192",
            "session_id": "my_session_id",
            "token": "my_token",
            "max_dave_protocol_version": 1,
        },
    }
    assert "my_token" not in repr(identify)
    assert json.loads(frames.encode(beat)) == {
        "op": 3,
        "d": {"t": 1501184119561, "seq_ack": 10},
    }
    assert frames.encode(frames.KeyPackage(data=b"abc")) == b"\x1aabc"


def test_binary_frames_carry_a_number():
    frame = frames.decode(b"\x01\x02\x1eabc")

    assert (frame.sequence, frame.opcode) == (258, frames.Opcode.WELCOME)
    assert bytes(frame.payload) == b"abc"


@pytest.mark.parametrize(
    "message", ["", "{}", "[]", b"", b"\0\1", '{"op":"x"}']
)
def test_a_broken_frame_is_one_error(message):
    with pytest.raises(errors.DecodeError):
        frames.decode(message)


@pytest.mark.parametrize(
    "key", [[7] * 31, [7] * 33, [777] * 32, [-7] * 32, "7" * 32, None]
)
def test_a_wrong_key_is_never_shown(key):
    raw = json.dumps({"secret_key": key}).encode()

    with pytest.raises(errors.DecodeError, match="secret_key") as caught:
        models.decode(raw, frames.SessionDescription)
    assert "7" not in str(caught.value)


def test_a_key_does_not_show_itself():
    raw = json.dumps({"secret_key": list(KEY)}).encode()

    description = models.decode(raw, frames.SessionDescription)

    assert description.secret_key.raw == KEY
    assert "LineKey object at" in repr(description)


# The line to the server.


def test_the_best_mode_wins(monkeypatch):
    assert ciphers.choose(["new", XCHACHA, AES]) == AES
    assert ciphers.choose([XCHACHA, "new"]) == XCHACHA
    with pytest.raises(errors.VoiceClosedError, match="only new to encrypt"):
        ciphers.choose(["new"])
    with pytest.raises(errors.VoiceClosedError, match="no way"):
        ciphers.choose([])

    def refuse(*_: object) -> bytes:
        raise ciphers.exceptions.UnavailableError

    slow = ciphers._MODES[AES]._replace(encrypt=refuse)
    monkeypatch.setitem(ciphers._MODES, AES, slow)
    assert ciphers.choose([AES, XCHACHA]) == XCHACHA


def packer(mode: str = AES, ssrc: int = 7) -> packets.Packer:
    return packets.Packer(ssrc, ciphers.Cipher(mode, KEY))


@pytest.mark.parametrize("mode", [AES, XCHACHA])
def test_packets_count_and_come_back(mode):
    here, there = packer(mode), packer(mode)
    first, second = here.pack(b"one"), here.pack(b"two")

    assert first[:12] == bytes.fromhex("8078 0000 00000000 00000007")
    assert second[:12] == bytes.fromhex("8078 0001 000003c0 00000007")
    assert (first[-4:], second[-4:]) == (b"\0\0\0\0", b"\0\0\0\1")
    assert b"one" not in first
    assert there.unpack(second) == packets.Received(7, 1, 960, b"two")
    assert there.unpack(first) == packets.Received(7, 0, 0, b"one")


def test_the_numbers_of_a_packet_start_over():
    here = packer()
    here._count = 2**16 - 1
    last, first = here.pack(b""), here.pack(b"")
    here._count = 2**32 // 960 + 1
    late = here.pack(b"")

    assert (last[2:4], first[2:4]) == (b"\xff\xff", b"\0\0")
    assert int.from_bytes(late[4:8]) == (2**32 // 960 + 1) * 960 - 2**32


def test_the_biggest_numbers_of_a_packet_are_read():
    head = bytes.fromhex("8078 ffff ffffffff 00000005")

    received = packer().unpack(lock(head, b"sound"))

    assert received == packets.Received(5, 2**16 - 1, 2**32 - 1, b"sound")


def test_a_nonce_is_never_used_twice():
    here = packer()
    here._cipher._count = 2**32 - 1
    here.pack(b"last")

    with pytest.raises(OverflowError):
        here.pack(b"one too many")


def lock(header: bytes, body: bytes) -> bytes:
    """Encrypts what a client other than Phobos may send."""
    nonce = b"\0\0\0\x09".ljust(12, b"\0")
    raw = bindings.crypto_aead_aes256gcm_encrypt(body, header, nonce, KEY)
    return header + raw + nonce[:4]


@pytest.mark.parametrize(
    ("first", "more", "body"),
    [
        (0x80, b"", b"sound"),
        (0x82, b"mix1mix2", b"sound"),
        (0x90, b"\xbe\xde\0\2", b"8 bytes.sound"),
        (0x91, b"mix1\xbe\xde\0\1", b"4 b.sound"),
        (0xA0, b"", b"sound\0\0\3"),
        (0xB0, b"\xbe\xde\0\0", b"sound\1"),
    ],
)
def test_only_the_sound_is_left_of_a_packet(first, more, body):
    header = bytes([first, 0xF8, 0, 1, 0, 0, 3, 0xC0, 0, 0, 0, 5]) + more

    received = packer().unpack(lock(header, body))
    assert received == packets.Received(5, 1, 960, b"sound")


def test_nothing_from_the_line_can_raise():
    good = packer().pack(b"sound")
    for size in range(len(good)):
        assert packer().unpack(good[:size]) is None
    for place in range(len(good)):
        broken = bytearray(good)
        broken[place] ^= 0x01
        assert packer().unpack(bytes(broken)) is None
    for first, body in itertools.product(range(256), (b"", b"\xff", b"\0")):
        header = bytes([first, 0x78]).ljust(80, b"\0")
        packer().unpack(lock(header[: 12 + 4 * (first & 15)], body))
    for _ in range(1000):
        packer().unpack(b"\x90\x78" + os.urandom(40))


EVERYONE = pytest.param(
    "255.255.255.255",
    marks=pytest.mark.skipif(
        sys.platform in {"darwin", "win32"},
        reason="These open such a line, and complain when it is used",
    ),
)


# Nobody may connect to the address that means everyone.
@pytest.mark.parametrize("host", [EVERYONE, "1.1.1.1\0", "\xe9" * 70])
async def test_an_address_without_a_way_is_explained(host):
    with pytest.raises(errors.VoiceClosedError, match="open a line"):
        await lines.Line.open(host, 9, print)


async def test_a_closed_line_stays_quiet(monkeypatch, caplog):
    monkeypatch.setattr(lines, "_KEEP_OPEN_SECONDS", 0.001)
    line = await lines.Line.open("127.0.0.1", 9, print)
    line.close()
    line.close()

    for _ in range(20):
        await asyncio.sleep(0.001)
    assert not [each for each in caplog.records if each.levelname == "ERROR"]
    assert line._timer is not None
    assert line._timer.cancelled()


async def test_a_line_that_breaks_while_waiting_is_explained():
    class CutSocket:
        async def receive(self) -> None:
            raise ConnectionResetError

    with pytest.raises(errors.VoiceClosedError, match="network cut it"):
        await sockets.Socket(CutSocket()).receive()


class DeadSocket:
    """A connection that ends while the bot speaks."""

    async def receive(self) -> str:
        raise errors.VoiceClosedError("Discord said why.", code=4006)

    async def send(self, _: str) -> None:
        raise errors.VoiceClosedError("The network cut it.")


async def test_the_reason_from_discord_wins():
    call = connection.Connection(
        DeadSocket(),
        voice.VoiceSession(
            guild_id=models.Snowflake(1),
            channel_id=models.Snowflake(2),
            user_id=models.Snowflake(BOT),
            session_id="abc",
            token=models.Secret("secret"),
            endpoint="",
        ),
        tracks=asyncio.Queue(),
        view=views.CallView(),
        user=threads.Loop(asyncio.get_running_loop()),
    )
    with pytest.raises(errors.VoiceClosedError, match="said why"):
        await call.run()


# What the user sees.


def packet(number: int) -> voice.Packet:
    return voice.Packet(user_id=models.Snowflake(BOT), opus=b"%d" % number)


async def test_a_slow_loop_loses_the_oldest_sounds(monkeypatch, caplog):
    monkeypatch.setattr(views, "_MOST_PACKETS", 10)
    view = views.CallView()
    listener = view.listen()
    for number in range(95):
        view.show_packet(packet(number))

    heard = [(await anext(listener)).opus for _ in range(5)]
    assert heard == [b"%d" % number for number in range(90, 95)]
    (warning,) = caplog.messages
    assert "too slow. 90 sounds are lost" in warning


@pytest.mark.parametrize("ending", ["break", "cancel"])
async def test_nothing_waits_for_a_loop_that_ended(
    monkeypatch, caplog, ending
):
    monkeypatch.setattr(views, "_MOST_PACKETS", 10)
    view = views.CallView()

    async def hear_one() -> None:
        async for _ in view.listen():
            break

    loop = asyncio.create_task(hear_one())
    await asyncio.sleep(0)
    if ending == "break":
        view.show_packet(packet(0))
    else:
        loop.cancel()
    await asyncio.wait([loop], timeout=5)
    assert loop.done()
    for number in range(100):
        view.show_packet(packet(number))
    assert not caplog.records

    del loop  # A cancelled task holds everything that it used.
    assert not view._listeners


async def test_a_loop_that_never_waits_leaves_room_for_others():
    view = views.CallView()
    steps: list[int] = []

    async def work() -> None:
        while True:
            steps.append(len(steps))
            await asyncio.sleep(0)

    task = asyncio.create_task(work())
    listener = view.listen()
    for number in range(100):
        view.show_packet(packet(number))
    for _ in range(100):
        await anext(listener)
    assert len(steps) > 90
    task.cancel()


async def test_the_first_reason_for_the_end_counts():
    view = views.CallView()
    listener = view.listen()
    view.show_packet(packet(1))
    view.end(errors.VoiceClosedError("First."))
    view.end(errors.VoiceClosedError("Second."))

    assert (await anext(listener)).opus == b"1"
    with pytest.raises(errors.VoiceClosedError, match="First"):
        await anext(listener)


# The beat.


def beat(*sent: float) -> list[float]:
    """Sends frames at these times. Returns when the next ones are due."""
    metronome = players.Metronome(players.HoleLog())
    metronome.start(sent[0])
    return [now + metronome.tick(now) for now in sent]


def test_small_delays_do_not_add_up(caplog):
    # The last one is 0.09 seconds late.
    due = beat(10, 10.02, 10.05, 10.15)

    assert due == pytest.approx([10.02, 10.04, 10.06, 10.08])
    assert not caplog.records


def test_a_missed_beat_is_told_and_nothing_hurries_after_it(caplog):
    due = beat(10, 10.13, 10.15, 13.57)

    # Nobody wants to hear all the late frames at once.
    assert due == pytest.approx([10.02, 10.15, 10.17, 13.59])
    (line,) = caplog.messages
    assert line.startswith("The sound was 0.1 seconds late, so the others")
    for advice in ("asyncio.sleep", "asyncio.to_thread", "ProcessPoolExec"):
        assert advice in line


def test_a_late_start_of_the_beat_counts_as_a_hole(caplog):
    metronome = players.Metronome(players.HoleLog())
    metronome.start(10)

    assert metronome.tick(13.4) == pytest.approx(0.02)
    assert "The sound was 3.4 seconds late" in caplog.text


def test_holes_are_told_once_a_minute(caplog):
    holes = players.HoleLog()
    counts = []
    for now in (100, 101, 159, 161, 220, 222):
        holes.tell(0.5, now=now)
        counts.append(len(caplog.records))

    assert counts == [1, 1, 1, 2, 2, 3]


# Who speaks.


def received(ssrc: int, sound: bytes) -> packets.Received:
    return packets.Received(ssrc, number=0, moment=0, sound=sound)


def test_a_sound_waits_for_its_name():
    known = speakers.Speakers()
    early = [received(ssrc, b"%d" % ssrc) for ssrc in (5, 6, 5)]

    assert [known.find(each) for each in early] == [None] * 3
    assert known.name(5, models.Snowflake(BOT)) == [early[0], early[2]]
    assert known.name(5, models.Snowflake(BOT)) == []
    assert known.find(early[0]) == BOT
    assert known.name(6, models.Snowflake(FRIEND)) == [early[1]]

    known.forget(models.Snowflake(BOT))
    assert known.find(early[0]) is None
    assert known.find(early[1]) == FRIEND


def test_sounds_without_a_name_do_not_fill_the_memory():
    known = speakers.Speakers()
    for number in range(10_000):
        known.find(received(5, b"%d" % number))

    kept = known.name(5, models.Snowflake(BOT))
    assert len(kept) == 500
    assert kept[-1].sound == b"9999"


# The end-to-end encryption.


def frame(opcode: frames.Opcode, payload: object) -> frames.Frame:
    """Writes a frame as Discord would."""
    if isinstance(payload, bytes):
        return frames.decode(b"\0\1" + opcode.to_bytes(1) + payload)
    return frames.decode(json.dumps({"op": opcode, "d": payload}))


def meet(number: int) -> tuple[groups.Group, groups.Group, mls.Group]:
    """Puts two people into one group, up to the given transition."""
    discord = mls.Group(2)
    people = [BOT, FRIEND]
    bot, friend = (
        groups.Group(user_id=user_id, channel_id=2) for user_id in people
    )
    proposals = {}
    for user_id, group in zip(people, (bot, friend), strict=True):
        (package,) = group.start(1)
        sender = frame(frames.Opcode.EXTERNAL_SENDER, discord.sender)
        assert group.handle(sender, people) == []
        proposals[user_id] = discord.add(user_id, package.data)
    raw = b"\0" + mls.vector(proposals[FRIEND].message)
    (answer,) = bot.handle(frame(frames.Opcode.PROPOSALS, raw), people)
    commit = mls.Commit(answer.data)
    assert discord.accept(commit, BOT) == [FRIEND]

    head = number.to_bytes(2)
    ready = [frames.TransitionReady(transition_id=number)] if number else []
    done = frame(frames.Opcode.ANNOUNCE_COMMIT, head + commit.message)
    assert bot.handle(done, people) == ready
    welcome = frame(frames.Opcode.WELCOME, head + commit.welcome)
    assert friend.handle(welcome, people) == ready
    return bot, friend, discord


def test_a_group_can_encrypt_only_after_the_transition():
    bot, friend, _ = meet(5)
    assert bot._dave.ready  # This is why nobody may look at it.
    assert not bot.can_encrypt

    other = frame(frames.Opcode.EXECUTE_TRANSITION, {"transition_id": 4})
    bot.handle(other, [FRIEND])
    assert not bot.can_encrypt

    now = frame(frames.Opcode.EXECUTE_TRANSITION, {"transition_id": 5})
    for group in (bot, friend):
        assert group.handle(now, [BOT, FRIEND]) == []
        assert group.can_encrypt
    sound = bot.encrypt(b"sound")
    assert b"sound" not in sound
    assert friend.decrypt(BOT, sound) == b"sound"


def test_sound_without_encryption_is_never_accepted():
    bot, friend, _ = meet(0)
    assert friend.decrypt(BOT, bot.encrypt(b"sound")) == b"sound"
    assert friend.decrypt(BOT, b"open sound") is None
    assert friend.decrypt(99, bot.encrypt(b"sound")) is None

    # Discord turns the encryption off, and on again.
    off = {"transition_id": 6, "protocol_version": 0}
    now = frame(frames.Opcode.EXECUTE_TRANSITION, {"transition_id": 6})
    friend.handle(frame(frames.Opcode.PREPARE_TRANSITION, off), [BOT])
    assert friend.decrypt(BOT, b"open sound") is None
    friend.handle(now, [BOT])
    assert friend.decrypt(BOT, b"open sound") is None
    assert not friend.can_encrypt

    again = {"epoch": 1, "protocol_version": 1}
    (package,) = friend.handle(
        frame(frames.Opcode.PREPARE_EPOCH, again), [BOT]
    )
    assert isinstance(package, frames.KeyPackage)
    assert friend.decrypt(BOT, b"open sound") is None


def test_a_group_with_a_stranger_is_not_joined():
    # Discord never said that 666 is in the call, but this group would
    # let that person hear the bot.
    discord = mls.Group(2)
    bot = groups.Group(user_id=BOT, channel_id=2)
    (package,) = bot.start(1)
    sender = frame(frames.Opcode.EXTERNAL_SENDER, discord.sender)
    bot.handle(sender, [FRIEND])
    friend = davey.DaveSession(1, FRIEND, 2)
    friend.set_external_sender(discord.sender)
    discord.add(FRIEND, friend.get_serialized_key_package())
    stranger = davey.DaveSession(1, 666, 2).get_serialized_key_package()
    proposals = [discord.add(BOT, package.data), discord.add(666, stranger)]
    answer = friend.process_proposals(
        davey.ProposalsOperationType.append,
        mls.vector(b"".join(each.message for each in proposals)),
        [BOT, FRIEND, 666],
    )
    assert answer is not None
    assert answer.welcome is not None
    commit = mls.Commit(answer.commit + answer.welcome)
    assert discord.accept(commit, FRIEND) == [BOT, 666]

    welcome = frame(frames.Opcode.WELCOME, b"\0\0" + commit.welcome)
    refusal, again = bot.handle(welcome, [FRIEND])

    assert isinstance(refusal, frames.InvalidCommitWelcome)
    assert isinstance(again, frames.KeyPackage)
    assert not bot.can_encrypt


@pytest.mark.parametrize("version", [2, -1])
def test_an_unknown_version_of_the_encryption_ends_the_call(version):
    group = groups.Group(user_id=BOT, channel_id=2)
    with pytest.raises(errors.VoiceClosedError, match="Update davey"):
        group.start(version)

    for epoch in (1, 2):
        change = {"epoch": epoch, "protocol_version": version}
        with pytest.raises(errors.VoiceClosedError, match="Update davey"):
            group.handle(frame(frames.Opcode.PREPARE_EPOCH, change), [])


def test_a_proposal_can_be_taken_back():
    bot, _, discord = meet(0)
    gone, stays = (
        discord.add(
            user_id,
            davey.DaveSession(1, user_id, 2).get_serialized_key_package(),
        )
        for user_id in (12, 13)
    )

    def propose(raw: bytes) -> list[frames.Command]:
        proposals = frame(frames.Opcode.PROPOSALS, raw)
        return list(bot.handle(proposals, [FRIEND, 12, 13]))

    propose(b"\0" + mls.vector(gone.message))
    assert propose(b"\1" + mls.vector(mls.vector(gone.reference))) == []
    (answer,) = propose(b"\0" + mls.vector(stays.message))
    assert mls.Commit(answer.data).references == [stays.reference]


def add_guest(discord: mls.Group, *members: groups.Group) -> None:
    """Lets a third person into the group, so its epoch is not 1."""
    everyone = [BOT, FRIEND, 12]
    package = davey.DaveSession(1, 12, 2).get_serialized_key_package()
    raw = b"\0" + mls.vector(discord.add(12, package).message)
    answers = [
        member.handle(frame(frames.Opcode.PROPOSALS, raw), everyone)
        for member in members
    ]
    commit = mls.Commit(answers[0][0].data)
    assert discord.accept(commit, BOT) == [12]
    done = frame(frames.Opcode.ANNOUNCE_COMMIT, b"\0\0" + commit.message)
    for member in members:
        assert member.handle(done, everyone) == []


def test_a_new_version_for_the_same_group_is_confirmed():
    bot, friend, discord = meet(0)
    add_guest(discord, bot, friend)
    change = {"epoch": 2, "protocol_version": 1, "transition_id": 7}
    prepare = frame(frames.Opcode.PREPARE_EPOCH, change)
    now = frame(frames.Opcode.EXECUTE_TRANSITION, {"transition_id": 7})
    sounds = [bot.encrypt(b"sound") for _ in range(3)]

    for group in (bot, friend):
        ready = frames.TransitionReady(transition_id=7)
        assert group.handle(prepare, [BOT, FRIEND]) == [ready]
        assert group.can_encrypt
        assert group.handle(now, [BOT, FRIEND]) == []

    sounds += [bot.encrypt(b"sound") for _ in range(3)]
    # The key stays. If the count started over, two would be the same,
    # and that breaks the encryption.
    assert len(set(sounds)) == 6
    assert {friend.decrypt(BOT, sound) for sound in sounds} == {b"sound"}


@pytest.mark.parametrize("more", [{}, {"transition_id": None}])
def test_a_new_group_needs_no_number_for_the_step(more):
    bot, *_ = meet(0)
    change = {"epoch": 1, "protocol_version": 1} | more

    (package,) = bot.handle(frame(frames.Opcode.PREPARE_EPOCH, change), [])

    assert isinstance(package, frames.KeyPackage)


def test_a_new_version_with_a_new_epoch_waits_for_the_commit():
    # The bot is ready only when it has the new keys. The commit brings
    # them, and the number of the transition as well.
    bot, *_ = meet(0)
    later = {"epoch": 2, "protocol_version": 1, "transition_id": 7}

    assert bot.handle(frame(frames.Opcode.PREPARE_EPOCH, later), []) == []
    assert bot.can_encrypt


@pytest.mark.parametrize(
    "opcode", [opcode for opcode in frames.Opcode if opcode > 20]
)
def test_nonsense_does_not_break_a_group(opcode):
    bot, *_ = meet(0)
    for raw in (b"", b"\0", b"\0\0", b"\1\2\3", b"\0" * 50, os.urandom(300)):
        try:
            answers = bot.handle(frame(opcode, raw), [FRIEND])
        except errors.DecodeError:
            continue
        if opcode not in {
            frames.Opcode.WELCOME,
            frames.Opcode.ANNOUNCE_COMMIT,
        }:
            assert answers == []


def test_a_channel_without_encryption_is_explained_once(caplog):
    off = {"transition_id": 6, "protocol_version": 0}
    group = groups.Group(user_id=BOT, channel_id=2)

    assert group.start(0) == []
    group.handle(frame(frames.Opcode.PREPARE_TRANSITION, off), [])

    assert not group.can_encrypt
    (line,) = caplog.messages
    assert line.startswith("Channel 2: This call has no end-to-end encryption")
    assert "sends no sound until it is on again" in line
    assert "stage channels" in line


def test_each_end_of_the_encryption_is_explained(caplog):
    bot, *_ = meet(0)
    for version in (0, 0, 1, 0):
        step = {"transition_id": 0, "protocol_version": version}
        bot.handle(frame(frames.Opcode.PREPARE_TRANSITION, step), [FRIEND])

    lines = [text for text in caplog.messages if "until it is on" in text]
    assert len(lines) == 2


def test_people_in_one_group_have_the_same_privacy_code():
    assert groups.Group(user_id=BOT, channel_id=2).privacy_code is None
    bot, friend, discord = meet(0)
    first = bot.privacy_code
    assert first == friend.privacy_code
    assert first is not None
    assert re.fullmatch(r"\d{30}", first)
    assert meet(0)[0].privacy_code != first

    add_guest(discord, bot, friend)
    assert bot.privacy_code == friend.privacy_code
    assert bot.privacy_code not in {None, first}

    off = {"transition_id": 0, "protocol_version": 0}
    bot.handle(frame(frames.Opcode.PREPARE_TRANSITION, off), [FRIEND])
    assert bot.privacy_code is None


def test_silence_stays_silent():
    bot, friend, _ = meet(0)
    silence = bot.encrypt(packets.SILENCE)

    assert packets.SILENCE == fake_discord.SILENCE
    assert friend.decrypt(BOT, silence) == packets.SILENCE
