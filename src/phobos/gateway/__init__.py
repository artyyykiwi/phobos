"""Connects to Discord and yields typed events."""

from phobos.gateway.client import GatewayClient
from phobos.gateway.presences import Presence

__all__ = ["GatewayClient", "Presence"]
