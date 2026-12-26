"""Moves sound to and from Discord, always end-to-end encrypted."""

from phobos.voice.client import VoiceClient
from phobos.voice.packets import Packet
from phobos.voice.sessions import Handshake
from phobos.voice.sessions import VoiceSession

__all__ = ["Handshake", "Packet", "VoiceClient", "VoiceSession"]
