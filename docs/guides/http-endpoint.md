# Commands over HTTP

Usually a bot connects to Discord and waits for events. There is a second way: Discord calls *your* web server whenever somebody uses a command. Then your program needs no connection that stays open. This guide shows a whole program for it, and what is different.

## Is this for you?

| It fits if | It does not fit if |
| --- | --- |
| you have a website already, and want a few commands for it | you want to try something out. A normal bot is ready much faster. |
| you use only commands, buttons and forms | you want to hear messages, new members or anything else |
| you run your program in several copies behind one address | your computer has no address that Discord can reach |

A server for this needs an address with `https`. The gateway needs only the token. [Interactions](../how-it-works/interactions.md#over-the-gateway-or-over-http) compares both ways. An app can use only one of them at a time.

## Install

Every request from Discord carries a signature. That is a kind of stamp that only Discord can make. Phobos needs a package to check it. The extra `http` brings it:

=== "uv"

    ```bash
    uv add "phobos-discord[http]"
    ```

=== "pip"

    ```bash
    pip install "phobos-discord[http]"
    ```

The web server in this guide is [aiohttp](https://docs.aiohttp.org/). You have it already, because Phobos uses it too.

## The whole program

```python title="server.py"
from collections.abc import AsyncGenerator
import os

from aiohttp import web

from phobos import commands
from phobos import endpoint
from phobos import interactions
from phobos import logs
from phobos import restful

# From the page "General Information" of your app. It is no secret.
KEY = "3b6a27bcceb6a42d62a3a8d02a6f0d73653215771de243a63ac048a18b59da29"

rest = restful.RESTClient(os.environ["DISCORD_TOKEN"])
registry = commands.CommandRegistry(rest)


@registry.command()
async def ping(context: interactions.Context) -> None:
    """Check that the server is awake."""
    await context.respond("Pong!")


door = endpoint.InteractionEndpoint(KEY, registry.handle, rest=rest)


async def open_all(server: web.Application) -> AsyncGenerator[None]:
    """Runs around the web server, from its start to its end."""
    async with rest, door:
        me = await rest.get_current_application()
        await rest.set_commands(me.id, registry.payload())
        yield


async def receive(request: web.Request) -> web.Response:
    """Gives each request from Discord to Phobos."""
    status, body = await door.handle(
        await request.read(),
        request.headers.get("X-Signature-Ed25519", ""),
        request.headers.get("X-Signature-Timestamp", ""),
    )
    return web.Response(
        status=status, body=body, content_type="application/json"
    )


logs.setup()
server = web.Application()
server.cleanup_ctx.append(open_all)
server.router.add_post("/", receive)
web.run_app(server, port=8080)
```

Follow one command through it, from Discord and back:

<figure class="diagram">
--8<-- "docs/assets/diagrams/endpoint-way.svg"
</figure>

- `receive` is the only part that knows about the web. It hands three things to [`door.handle`][phobos.endpoint.InteractionEndpoint.handle]: the body and two headers. Then it sends back the status and the body that it gets.
- `door` checks that the request really comes from Discord. If not, it answers with 401, and your code never hears of it.
- `registry` holds your commands and finds the right one. It takes them as a bot does: with `registry.command()`, `registry.group(...)`, or `registry.add(Ping())` for a class. [Commands](commands.md) explains all of them.
- The answer of your function does not go back through the web server. It is [a REST call](rest.md) of its own. That is why `rest` is in the program, and why it needs the token. Only `bot.Bot()` finds the token by itself.
- `open_all` uploads the commands. `bot.Bot` does that by itself, but here nobody else would. Every start may do it.

With `rest=rest`, the objects in your commands can act, such as `context.member.add_role(...)`. Without it, they are only for reading.

## Tell Discord the address

1. Put the public key of your app into the program. It stands in the [Developer Portal](https://discord.com/developers/applications), on the page **General Information**.
2. Start the program. It must run already, because Discord tests the address when you save it.
3. Write the address into the field **Interactions Endpoint URL** on the same page, and save.

Discord must reach the program over the internet, with `https`. While you try things out, a tunnel such as [ngrok](https://ngrok.com/) gives your own computer such an address. Later, this is the job of a web server like nginx in front of your program, or of the service that runs it.

!!! warning "The gateway gets quiet"

    From now on, no command and no click reaches a bot that is connected in the normal way. To go back, empty the field.

## Buttons and forms

A [`components.ComponentRegistry`][phobos.components.ComponentRegistry] does for buttons what the other registry does for commands. Make a button with `components.button`, and give it to `clicks.add`. The endpoint has only one handler, so write a small function that asks both. Each one ignores what belongs to the other:

```python
public_key = "3b6a27bcceb6a42d62a3a8d02a6f0d73653215771de243a63ac048a18b59da29"
slash = commands.CommandRegistry(rest)
clicks = components.ComponentRegistry(rest)


async def handle(event: events.InteractionCreate) -> None:
    """Gives commands to one registry, and clicks to the other."""
    await slash.handle(event)
    await clicks.handle(event)


door = endpoint.InteractionEndpoint(public_key, handle, rest=rest)
```

[`examples/buttons.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/buttons.py) has a button, a menu and a form to add.

## Another web server

aiohttp is only one choice. `door.handle` works in every web framework that uses `async`. There are three rules:

- **Pass on the body as it came**, byte for byte. If you read the JSON and write it again, the signature does not fit any more.
- **Return the status and the body.** The type of the content is `application/json`.
- **The program must go on after the answer**, because your command still runs then. With Django, this is only so with ASGI, and not with WSGI. A service that stops your program after each request does not fit either.

`handle` does not wait for your command. So a slow command does not hold up the web server, and Phobos shows "thinking" after two seconds, just as in a normal bot.

At the end, stop the web server first, and leave the `async with` block after that. The block gives running commands five seconds to finish.

## Events over HTTP

Discord can send a few events to a web server too. It calls them webhook events. They come when somebody adds or removes your app, or buys something in it. The rest are for games that use Discord for their chat. No other event comes this way, so for the messages and members of a server you still need [the gateway](events.md).

The class for it is [`endpoint.WebhookEventEndpoint`][phobos.endpoint.WebhookEventEndpoint]. In the place of the registry stands a [`listeners.Dispatcher`][phobos.listeners.Dispatcher] with your handlers:

```python
dispatcher = listeners.Dispatcher()


@dispatcher.listen()
async def greet(event: events.ApplicationAuthorized) -> None:
    """Runs when somebody adds the app."""
    place = event.guild.name if event.guild else "their own account"
    print(f"{event.user.display_name} added the app to {place}.")


@dispatcher.listen()
async def thank(event: events.EntitlementCreate) -> None:
    """Runs when somebody buys something."""
    print("Somebody bought", event.sku_id)


door = endpoint.WebhookEventEndpoint(public_key, dispatcher)
```

The function `receive` stays the same. [`examples/webhook_events_alone.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/webhook_events_alone.py) is a whole program. In the settings of your app, this address belongs on the page **Webhooks**, into the field **Endpoint URL**. There you also choose the events. It works beside a normal bot, because it has nothing to do with the other field. But give it a dispatcher of its own. What somebody buys comes over the gateway too, and a handler for both would run twice.

Such an event is not a message from the gateway:

- It can come late, or in another order. It can also come twice, because Discord sends it again if your answer does not arrive within 3 seconds. If it is about money, remember the ID, and do nothing the second time.
- Phobos says "got it" at once and runs your handlers after that. If a handler fails, the event does not come again. The error is in the log.

`events.WEBHOOK_KINDS` has the names of all events that can come this way.

## What goes wrong

### Discord does not accept the address

Discord tests the address when you save it. It sends one good request and one with a wrong signature, and looks at both answers.

- Does the program run, and does the address lead to it? Open the address in a browser. An error 405 is a good sign, because the program takes only `POST`.
- Is it the public key of the same app?
- Does something in front of your program change the body?

### `Phobos refused a request with a wrong signature.`

A few of these are normal, because Discord sends some on purpose. If the log has one for every command, the public key belongs to another app, or the body was changed on the way.

### `ValueError: This is not the public key of an application.`

The public key is a text of 64 letters and digits. The token and the ID of the app are something else.

### `ImportError: phobos.endpoint needs the package pynacl.`

Install Phobos with its extra: `phobos-discord[http]`.

### The commands do not show up in Discord

Has the program called `rest.set_commands`? In `server.py`, this happens in `open_all`. Without `server.cleanup_ctx.append(open_all)`, nobody runs it.

### `The client is not open. Use it inside async with.`

`rest` is not open. This also happens without `open_all`.

### `Phobos got a request without an event.`

The address for events stands in the field for commands, **Interactions Endpoint URL**. The other way round, the log says `Phobos cannot read an interaction, so nobody answers it.` Each field needs the address of its own endpoint.

--8<-- "help.md"

## Next

- [Interactions](../how-it-works/interactions.md): what is in a request, and how the signature works
- [Buttons, menus and forms](components.md): more for your registry
- [Log in with Discord](login.md): let your website know who visits it
- [Security](security.md): what else to look at when your program is on the internet
