"""A small Discord on this computer, for tests.

It speaks the real protocol over real sockets. It shares no code with
`phobos`, so a mistake there cannot hide here.
"""

from fake_discord.callers import FakeCaller
from fake_discord.callers import Opcode as VoiceOpcode
from fake_discord.gateway import FakeConnection
from fake_discord.gateway import FakeGateway
from fake_discord.gateway import FakeSession
from fake_discord.gateway import Frame
from fake_discord.gateway import Opcode
from fake_discord.interactions import FakeInteraction
from fake_discord.interactions import FakePerson
from fake_discord.rest import FakeREST
from fake_discord.voice import SILENCE
from fake_discord.voice import FakeVoice
from fake_discord.waiting import until

__all__ = [
    "SILENCE",
    "FakeCaller",
    "FakeConnection",
    "FakeGateway",
    "FakeInteraction",
    "FakePerson",
    "FakeREST",
    "FakeSession",
    "FakeVoice",
    "Frame",
    "Opcode",
    "VoiceOpcode",
    "until",
]
