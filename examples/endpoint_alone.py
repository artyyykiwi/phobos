"""Answers a slash command over HTTP, without a gateway connection.

Your application is on https://discord.com/developers/applications. Put
its public key into DISCORD_PUBLIC_KEY and the token of its bot into
DISCORD_TOKEN. Then run this file with the ID of the application.

Discord must reach port 8080 of this computer over HTTPS, for example
through a tunnel. While this file runs, write the address into the field
"Interactions Endpoint URL" of your application.
"""

import argparse
from collections.abc import AsyncGenerator
import logging
import os
import random
from typing import override

from aiohttp import web

from phobos import commands
from phobos import endpoint
from phobos import interactions
from phobos import restful


class Roll(commands.Command):
    """The command `/roll`."""

    name = "roll"
    description = "Roll a die"
    sides = commands.integer("How many sides", default=6, min_value=2)

    @override
    async def run(self, context: interactions.Context) -> None:
        """Answers over REST, not in the web request."""
        await context.respond(f"You rolled {random.randint(1, self.sides)}")


def build(application_id: int) -> web.Application:
    """Returns a web server with one address."""
    rest = restful.RESTClient(os.environ.get("DISCORD_TOKEN", ""))
    registry = commands.CommandRegistry(rest)
    registry.add(Roll())
    door = endpoint.InteractionEndpoint(
        os.environ.get("DISCORD_PUBLIC_KEY", ""), registry.handle
    )

    async def open_all(_: web.Application) -> AsyncGenerator[None]:
        """Runs around the server, so commands can end before REST."""
        async with rest, door:
            # Discord counts only new ones, so every start may do this.
            await rest.set_commands(application_id, registry.payload())
            yield

    async def receive(request: web.Request) -> web.Response:
        """Receives everything Discord sends to this bot."""
        status, body = await door.handle(
            await request.read(),
            request.headers.get("X-Signature-Ed25519", ""),
            request.headers.get("X-Signature-Timestamp", ""),
        )
        return web.Response(
            status=status, body=body, content_type="application/json"
        )

    server = web.Application()
    server.cleanup_ctx.append(open_all)
    server.router.add_post("/", receive)
    return server


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("application", type=int)
    web.run_app(build(parser.parse_args().application), port=8080)
