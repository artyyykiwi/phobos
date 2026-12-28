"""Moves sound to and from Discord, always end-to-end encrypted."""

from phobos.voice.client import VoiceClient
from phobos.voice.joining import Gateway
from phobos.voice.joining import Subscriber
from phobos.voice.joining import join
from phobos.voice.queues import Call
from phobos.voice.queues import Player
from phobos.voice.queues import Song
from phobos.voice.sessions import Handshake
from phobos.voice.sessions import VoiceSession
from phobos.voice.sound.packets import Packet

__all__ = [
    "Call",
    "Gateway",
    "Handshake",
    "Packet",
    "Player",
    "Song",
    "Subscriber",
    "VoiceClient",
    "VoiceSession",
    "join",
]
