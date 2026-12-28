"""Connects to Discord and yields typed events."""

from phobos.gateway.client import GatewayClient
from phobos.gateway.presences import Presence
from phobos.gateway.presences import competing
from phobos.gateway.presences import listening
from phobos.gateway.presences import playing
from phobos.gateway.presences import saying
from phobos.gateway.presences import streaming
from phobos.gateway.presences import watching

__all__ = [
    "GatewayClient",
    "Presence",
    "competing",
    "listening",
    "playing",
    "saying",
    "streaming",
    "watching",
]
