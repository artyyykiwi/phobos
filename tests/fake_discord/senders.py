"""Discord, when it calls the web server of a bot."""

import time
from typing import Any, NamedTuple

import aiohttp
from cryptography.hazmat.primitives.asymmetric import ed25519
import msgspec

type Json = dict[str, Any]

PING: Json = {"type": 1}
"""All that Discord's documentation promises about a `PING`."""

EVENT_PING: Json = {"version": 1, "application_id": "9", "type": 0}
"""The one for the address of webhook events, which wants no answer."""


def wrap(name: str, data: Json | None = None) -> Json:
    """Puts an event into its two envelopes."""
    event = {"type": name, "timestamp": "2024-10-18T14:42:53.064834"}
    if data is not None:
        event["data"] = data
    return EVENT_PING | {"type": 1, "event": event}


class Reply(NamedTuple):
    """What the web server of the bot said."""

    status: int
    body: bytes
    content_type: str


class FakeSender:
    """Signs what it sends, with a key of its own."""

    def __init__(self) -> None:
        self._key = ed25519.Ed25519PrivateKey.generate()

    @property
    def public_key(self) -> str:
        """What the developer portal shows."""
        return self._key.public_key().public_bytes_raw().hex()

    def sign(self, body: bytes, timestamp: str) -> str:
        return self._key.sign(timestamp.encode() + body).hex()

    async def accepts(self, url: str) -> bool:
        """Tries the address, as Discord does when someone saves it.

        It sends a `PING`, and also one with a wrong signature.
        """
        right = await self.send(url, PING)
        wrong = await self.send(url, PING, signature="00" * 64)
        return (
            right.status == 200
            and right.content_type == "application/json"
            and msgspec.json.decode(right.body) == {"type": 1}
            and wrong.status == 401
        )

    async def accepts_events(self, url: str) -> bool:
        """The same for an address of webhook events."""
        right = await self.send(url, EVENT_PING)
        wrong = await self.send(url, EVENT_PING, signature="00" * 64)
        return (right.status, right.body, wrong.status) == (204, b"", 401)

    async def send_event(
        self, url: str, name: str, data: Json | None = None
    ) -> Reply:
        """Sends an event in its two envelopes."""
        return await self.send(url, wrap(name, data))

    async def send(
        self, url: str, event: Json, *, signature: str | None = None
    ) -> Reply:
        """Sends an interaction, or anything else.

        Args:
            url: The address of the bot.
            event: What `FakePerson` returned, for example.
            signature: Without it, the right one.
        """
        body = msgspec.json.encode(event)
        timestamp = str(int(time.time()))
        if signature is None:
            signature = self.sign(body, timestamp)
        headers = {
            "Content-Type": "application/json",
            "X-Signature-Ed25519": signature,
            "X-Signature-Timestamp": timestamp,
        }
        async with (
            aiohttp.ClientSession() as session,
            session.post(url, data=body, headers=headers) as response,
        ):
            return Reply(
                response.status, await response.read(), response.content_type
            )
