"""Hears over HTTP who adds an app and who buys something in it.

Your application is on https://discord.com/developers/applications. Put
its public key into DISCORD_PUBLIC_KEY, and run this file. It needs no
bot and no token.

Discord must reach port 8080 of this computer over HTTPS, for example
through a tunnel. While this file runs, open the page Webhooks of your
application. Write the address into the field "Endpoint URL", and choose
the events Application Authorized and Entitlement Create.
"""

from collections.abc import AsyncGenerator
import logging
import os

from aiohttp import web

from phobos import endpoint
from phobos import events
from phobos import listeners
from phobos import models

dispatcher = listeners.Dispatcher()

purchases: dict[models.Snowflake, events.EntitlementCreate] = {}
"""What people bought. A real app writes this into a database."""


@dispatcher.listen(events.ApplicationAuthorized)
async def greet(event: events.ApplicationAuthorized) -> None:
    """Runs when someone adds the app."""
    place = event.guild.name if event.guild else "their own account"
    print(f"{event.user.display_name} added the app to {place}")


@dispatcher.listen(events.EntitlementCreate)
async def remember(event: events.EntitlementCreate) -> None:
    """Runs when someone buys something."""
    # Discord may send an event twice. With the ID as the key, that
    # changes nothing.
    purchases[event.id] = event
    print(f"There are {len(purchases)} purchases")


def build() -> web.Application:
    """Returns a web server with one address."""
    door = endpoint.WebhookEventEndpoint(
        os.environ.get("DISCORD_PUBLIC_KEY", ""), dispatcher
    )

    async def open_all(_: web.Application) -> AsyncGenerator[None]:
        """Runs around the server, so the handlers can end after it."""
        async with door:
            yield
        await dispatcher.finish()

    async def receive(request: web.Request) -> web.Response:
        """Receives everything Discord sends to this address."""
        status, body = await door.handle(
            await request.read(),
            request.headers.get("X-Signature-Ed25519", ""),
            request.headers.get("X-Signature-Timestamp", ""),
        )
        return web.Response(status=status, body=body)

    server = web.Application()
    server.cleanup_ctx.append(open_all)
    server.router.add_post("/", receive)
    return server


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    web.run_app(build(), port=8080)
