"""Calls Discord's HTTP API within its limits. Needs no gateway."""

from phobos.restful.client import RESTClient
from phobos.restful.webhooks import WebhookClient

__all__ = ["RESTClient", "WebhookClient"]
