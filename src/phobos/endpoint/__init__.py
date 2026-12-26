"""Receives interactions over HTTP, without a gateway connection."""

from phobos.endpoint.interactions import InteractionEndpoint
from phobos.endpoint.interactions import InteractionHandler

__all__ = ["InteractionEndpoint", "InteractionHandler"]
