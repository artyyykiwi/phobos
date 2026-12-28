"""A small Discord on this computer, for tests.

It speaks the real protocol over real sockets. It shares no code with
`phobos`, so a mistake there cannot hide here.
"""

from fake_discord.callers import FakeCaller
from fake_discord.callers import Opcode as VoiceOpcode
from fake_discord.channels import FakeChannels
from fake_discord.gateway import FakeConnection
from fake_discord.gateway import FakeGateway
from fake_discord.gateway import FakeSession
from fake_discord.gateway import Frame
from fake_discord.gateway import Opcode
from fake_discord.interactions import FakeInteraction
from fake_discord.interactions import FakePerson
from fake_discord.rest import FakeREST
from fake_discord.senders import PING
from fake_discord.senders import FakeSender
from fake_discord.voice import SILENCE
from fake_discord.voice import FakeVoice
from fake_discord.waiting import TICK
from fake_discord.waiting import JumpingLoop
from fake_discord.waiting import until

__all__ = [
    "PING",
    "SILENCE",
    "TICK",
    "FakeCaller",
    "FakeChannels",
    "FakeConnection",
    "FakeGateway",
    "FakeInteraction",
    "FakePerson",
    "FakeREST",
    "FakeSender",
    "FakeSession",
    "FakeVoice",
    "Frame",
    "JumpingLoop",
    "Opcode",
    "VoiceOpcode",
    "until",
]
