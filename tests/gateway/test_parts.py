"""The parts of the gateway that need no network and no clock."""

import itertools
import random
import zlib

import msgspec
import pytest

from phobos import errors
from phobos import events
from phobos import intents
from phobos import models
from phobos.gateway import frames
from phobos.gateway import limits
from phobos.gateway import session
from phobos.gateway import sockets

IDENTIFY = frames.Identify(
    token=models.Secret("abc"),
    intents=intents.Intents.GUILDS,
    properties=frames.Properties(os="linux"),
)
READY = events.Ready(
    user=models.User(id=models.Snowflake(1)),
    session_id="s1",
    resume_gateway_url="wss://resume",
)


def running_session() -> session.Session:
    known = session.Session(IDENTIFY, url="wss://first")
    known.advance(7)
    known.accept(READY)
    return known


def test_frames_have_discords_shape():
    assert msgspec.json.decode(frames.encode(IDENTIFY)) == {
        "op": 2,
        "d": {
            "token": "abc",
            "intents": 1,
            "properties": {
                "os": "linux",
                "browser": "phobos",
                "device": "phobos",
            },
        },
    }
    assert frames.encode_heartbeat(None) == b'{"op":1,"d":null}'
    assert frames.encode_heartbeat(7) == b'{"op":1,"d":7}'
    assert "abc" not in repr(IDENTIFY)


def test_only_4096_bytes_fit():
    def sized(size: int) -> frames.Identify:
        token = models.Secret("a" * size)
        return msgspec.structs.replace(IDENTIFY, token=token)

    room = 4096 - len(frames.encode(sized(0)))
    assert len(frames.encode(sized(room))) == 4096
    with pytest.raises(errors.PayloadTooLargeError, match="Identify has 4097"):
        frames.encode(sized(room + 1))


@pytest.mark.parametrize("code", [None, 1000, 1006, 4001, 4003, 4008])
def test_most_losses_resume(code):
    known = running_session()

    known.lose(code)

    assert known.url == "wss://resume"
    assert known.greeting == frames.Resume(
        token=models.Secret("abc"), session_id="s1", sequence=7
    )


@pytest.mark.parametrize("code", [4007, 4009])
def test_some_losses_need_a_new_session(code):
    known = running_session()

    known.lose(code)

    assert known.url == "wss://first"
    assert known.greeting is IDENTIFY
    assert known.sequence is None


def test_a_session_that_never_started_leaves_no_number():
    fresh = session.Session(IDENTIFY, url="wss://first")
    fresh.advance(1)  # READY came, but nobody could read it.

    fresh.lose(None)

    assert fresh.sequence is None


@pytest.mark.parametrize("code", [4004, 4010, 4011, 4012, 4013, 4014])
def test_final_losses_raise_and_explain(code):
    with pytest.raises(errors.GatewayClosedError, match=str(code)) as caught:
        running_session().lose(code)

    assert caught.value.code == code


def test_a_refused_intent_is_named():
    wanted = intents.Intents.GUILDS | intents.PRIVILEGED
    greedy = frames.Identify(
        token=IDENTIFY.token,
        intents=wanted & ~intents.Intents.GUILD_PRESENCES,
        properties=frames.Properties(),
    )

    with pytest.raises(errors.GatewayClosedError) as caught:
        session.Session(greedy, url="wss://first").lose(4014)

    text = str(caught.value)
    assert "intents: GUILD_MEMBERS, MESSAGE_CONTENT. Turn it on" in text


def test_the_address_changes_until_discord_accepts():
    known = running_session()
    seen = []
    for _ in range(4):
        known.lose(None)
        seen.append(known.url)
    known.accept(events.Resumed())
    known.lose(None)

    assert seen == ["wss://resume", "wss://first"] * 2
    assert known.url == "wss://resume"


def test_the_limiter_counts_any_stretch_of_time():
    limiter = limits.SendLimiter(most=3, seconds=10)
    for now in (0, 4, 9):
        assert limiter.wait(now) == 0
        limiter.count(now)

    assert limiter.wait(9) == 1  # The first one is too old at 10.
    assert limiter.wait(10) == 0
    limiter.count(10)
    assert limiter.wait(10) == 4  # The next one is too old at 14.


def test_the_limiter_leaves_room_for_heartbeats():
    limiter = limits.SendLimiter()
    for _ in range(110):
        assert limiter.wait(0) == 0
        limiter.count(0)

    assert limiter.wait(0) == 60


def test_the_backoff_grows_up_to_a_limit():
    backoff = limits.Backoff()
    waits = [backoff.after(0) for _ in range(5000)]

    assert 0.75 <= waits[0] <= 1
    assert waits[:5] == sorted(waits[:5])
    assert 80 <= min(waits[10:])
    assert max(waits) <= 180


@pytest.mark.parametrize("luck", [min, max, random.uniform])
def test_a_day_of_failures_starts_fewer_than_1000_sessions(luck, monkeypatch):
    monkeypatch.setattr(random, "uniform", luck)
    # The server works for a while, then refuses a few times, and so on.
    for life in (0, 1, 41, 119, 120, 121, 600):
        for refusals in range(9):
            lives = itertools.cycle([life] + [0] * refusals)
            backoff, now, sessions = limits.Backoff(), 0.0, 0
            while now < 24 * 60 * 60:
                sessions += 1
                lived = next(lives)
                now += lived + backoff.after(lived)
            assert sessions < 750


def test_a_long_life_makes_up_for_failures():
    backoff = limits.Backoff()
    for _ in range(5):
        backoff.after(0)

    assert backoff.after(3600) == 0
    assert backoff.after(0) <= 1


def test_the_inflater_joins_pieces():
    packer = zlib.compressobj()
    inflater = sockets.Inflater()
    for text in (b'{"op":10}', b'{"op":11}'):
        packed = packer.compress(text) + packer.flush(zlib.Z_SYNC_FLUSH)

        assert inflater.feed(packed[:5]) is None
        assert inflater.feed(packed[5:]) == text
