"""The fake must be as strict as Discord, or it hides mistakes."""

import asyncio
import json

import aiohttp
import pytest

import fake_discord
from phobos import models
from phobos import voice
from phobos.voice.encryption import ciphers
from phobos.voice.encryption import groups
from phobos.voice.sound import packets
from phobos.voice.sound import players

IDENTIFY = {
    "op": 0,
    "d": {
        "token": "fake-voice-token",
        "server_id": "1",
        "user_id": "10",
        "session_id": "abc",
        "max_dave_protocol_version": 1,
    },
}
ADDRESS = {"address": "1.2.3.4", "port": 5, "mode": "aead_aes256_gcm_rtpsize"}


def greet(**changes: object) -> dict:
    return IDENTIFY | {"d": IDENTIFY["d"] | changes}


def select(protocol: str = "udp", **changes: object) -> dict:
    return {"op": 1, "d": {"protocol": protocol, "data": ADDRESS | changes}}


async def talk(server, *frames: dict) -> int | None:
    """Says all this without waiting, and returns the close code."""
    async with (
        aiohttp.ClientSession() as http,
        http.ws_connect(f"{server.url}/?v=8") as socket,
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
        (4003, [select()]),
        (4004, [greet(token="wrong")]),
        (4005, [IDENTIFY, IDENTIFY]),
        (4009, [IDENTIFY]),
        (4012, [IDENTIFY, select("webrtc")]),
        (4016, [IDENTIFY, select(mode="xsalsa20_poly1305")]),
        (4017, [greet(max_dave_protocol_version=0)]),
        (4020, [IDENTIFY, select()]),
    ],
)
async def test_every_mistake_closes_with_discords_code(code, frames):
    async with fake_discord.FakeVoice() as server:
        server.heartbeat_interval = 0.1

        assert await asyncio.wait_for(talk(server, *frames), 5) == code


LINE = ADDRESS | {"port": "5"}


@pytest.mark.parametrize(
    ("opcode", "good", "wrong"),
    [
        (0, IDENTIFY["d"], {"server_id": 1}),
        (0, IDENTIFY["d"], {"session_id": None}),
        (0, IDENTIFY["d"], {"dave": 1}),
        (1, select()["d"], {"data": LINE}),
        (3, {"t": 5, "seq_ack": -1}, {"seq_ack": None}),
        (5, {"speaking": 1, "delay": 0, "ssrc": 1}, {"speaking": True}),
        (23, {"transition_id": 0}, {"transition_id": "0"}),
        (31, {"transition_id": 0}, {"transition_id": None}),
        (26, {}, {}),  # This one must be binary.
    ],
)
async def test_a_frame_of_the_wrong_kind_is_found(opcode, good, wrong):
    with pytest.raises(AssertionError, match="wrong frame"):
        async with fake_discord.FakeVoice() as server:
            bad = {"op": opcode, "d": good | wrong}

            assert await talk(server, bad) == 4020


@pytest.mark.parametrize("query", ["", "?v=4"])
async def test_a_client_without_the_newest_version_is_found(query):
    with pytest.raises(AssertionError, match="version 8"):
        async with (
            fake_discord.FakeVoice() as server,
            aiohttp.ClientSession() as http,
            http.ws_connect(f"{server.url}/{query}"),
        ):
            pass


def session(server, user_id: int) -> voice.VoiceSession:
    return voice.VoiceSession(
        guild_id=models.Snowflake(1),
        channel_id=models.Snowflake(2),
        user_id=models.Snowflake(user_id),
        session_id="abc",
        token=models.Secret(server.token),
        endpoint=server.url,
    )


async def play_wrongly(server) -> None:
    """Two people meet, and one of them breaks a rule."""

    async def song():
        for _ in range(3):
            yield b"hum"

    async with (
        voice.VoiceClient(session(server, 10)) as call,
        voice.VoiceClient(session(server, 11)),
        asyncio.timeout(5),
    ):
        await call.play(song())


def say_nothing(monkeypatch) -> None:
    async def stay_quiet(is_on: bool) -> None:
        pass

    real = players.TrackPlayer.__init__

    def prepare(self, tracks, **named) -> None:
        real(self, tracks, **named | {"speak": stay_quiet})

    monkeypatch.setattr(players.TrackPlayer, "__init__", prepare)


def send_openly(monkeypatch) -> None:
    monkeypatch.setattr(groups.Group, "encrypt", lambda _, opus: opus)


def trust_ready(monkeypatch) -> None:
    ready = property(lambda self: self._dave.ready)
    monkeypatch.setattr(groups.Group, "can_encrypt", ready)
    marked = b"sound\xfa\xfa"  # davey itself would refuse it.
    monkeypatch.setattr(groups.Group, "encrypt", lambda *_: marked)


def count_wrongly(part: type) -> object:
    def patch(monkeypatch) -> None:
        name = "encrypt" if part is ciphers.Cipher else "pack"
        real = getattr(part, name)

        def start_over(self, *values) -> bytes:
            self._count = 0
            return real(self, *values)

        monkeypatch.setattr(part, name, start_over)

    return patch


@pytest.mark.parametrize(
    ("mistake", "text"),
    [
        (send_openly, "The server can read a sound"),
        (trust_ready, "Sound came before the keys were there"),
        (say_nothing, "Sound came without Speaking"),
        (count_wrongly(ciphers.Cipher), "used a nonce twice"),
        (count_wrongly(packets.Packer), "Wrong steps between packets"),
    ],
)
async def test_a_client_that_breaks_a_rule_is_found(
    monkeypatch, mistake, text
):
    mistake(monkeypatch)
    with pytest.raises(AssertionError, match=text):
        async with fake_discord.FakeVoice() as server:
            if mistake is trust_ready:
                server.first_transition = 7
                server.starts_transitions = False
            await play_wrongly(server)
