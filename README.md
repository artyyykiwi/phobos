<p align="center">
  <img src="assets/banner.png" alt="Phobos: an async Discord framework for Python. One package, every part works alone." width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-55dd99?labelColor=0a0404" alt="Python 3.12, 3.13 and 3.14">
  <img src="https://img.shields.io/badge/typed-mypy%20%2B%20pyright%20strict-55dd99?labelColor=0a0404" alt="Typed, and checked by mypy and pyright in strict mode">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-55dd99?labelColor=0a0404" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/status-being%20written-dd88cc?labelColor=0a0404" alt="Being written">
</p>

Phobos is an async Discord framework for Python. Build a whole bot with it, or take only the part you need: the gateway, REST, voice, or a single webhook.

> [!WARNING]
> **Phobos is still being written, so names can change.** It is tested against a small Discord that runs on the same computer, and not yet against the real one.

## Install

Phobos needs Python 3.12 or newer. It is not on PyPI yet, and the `phobos` package there is a different project. So install it from here:

```bash
uv add git+https://github.com/artyyykiwi/phobos
```

With pip, use `pip install git+https://github.com/artyyykiwi/phobos`.

## A whole bot

Put your bot's token into `DISCORD_TOKEN`, run this, and write `/ping` in a server where the bot is.

```python
import asyncio
import contextlib
import logging
import os

from phobos import commands
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import interactions
from phobos import restful


@commands.command()
async def ping(context: interactions.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


async def main() -> None:
    """Tells Discord about the command, and answers it."""
    token = os.environ.get("DISCORD_TOKEN", "")
    async with (
        restful.RESTClient(token) as rest,
        gateway.GatewayClient(token, intents=intents.Intents(0)) as client,
    ):
        registry = commands.CommandRegistry(rest)
        registry.add(ping)
        async for event in client:
            if isinstance(event, events.Ready) and event.application:
                application_id = event.application.id
                await rest.set_commands(application_id, registry.payload())
            elif isinstance(event, events.InteractionCreate):
                await registry.handle(event)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    with contextlib.suppress(KeyboardInterrupt):  # Ctrl+C ends it.
        asyncio.run(main())
```

Each part is an ordinary object that you put together yourself. A `Bot` that does this for you comes later.

## Write it your way

A command can be a function or a class. Discord gets the same command from both:

```python
@commands.command()
async def roll(
    context: interactions.Context,
    sides: Annotated[int, commands.integer("How many", min_value=1)] = 6,
) -> None:
    """Roll a die."""
    await context.respond(f"You rolled {random.randint(1, sides)}.")


class Roll(commands.Command):
    name = "roll"
    description = "Roll a die"
    sides = commands.integer("How many", min_value=1, default=6)

    async def run(self, context: interactions.Context) -> None:
        await context.respond(f"You rolled {random.randint(1, self.sides)}.")
```

With `chat`, the same command also answers `!roll 20` in a message.

## Take only what you need

A webhook needs no bot and no token, only its URL:

```python
async with restful.WebhookClient(url) as hook:
    await hook.send("Build 42 passed")
```

## What you can count on

- **No accidental pings.** When your bot repeats what someone wrote, it never pings `@everyone` or a role, unless you allow it.
- **Your token stays secret.** Phobos never writes it into a log or an error.
- **Buttons survive a restart.** Buttons, menus and forms carry their data in the message, so an old one still works.
- **Mistakes show up early.** A command that could not work raises an error when you add it, not when someone uses it. The error says how to fix it.
- **A lost connection comes back.** The gateway connects again and continues where it stopped, so you also get the events from the time in between.
- **Discord's limits are kept.** Phobos waits when it has to, for each route and for the whole bot.
- **Voice is always end-to-end encrypted.**

## The parts

| Part | What it does |
| --- | --- |
| `gateway` | Connects, stays connected, and yields typed events |
| `restful` | Sends messages and makes any other call, within Discord's limits |
| `models` | Every object that Discord sends, as a typed class with helpers such as `user.avatar_url` |
| `layouts` | Builds embeds, polls and layouts, and checks them before they leave |
| `listeners` | Sends events to your functions and classes, in any of six styles |
| `commands` | Slash commands and right clicks, as classes or functions, with checks, cooldowns and answers in time |
| `components` | Buttons, menus, forms and pages that still work after a restart |
| `chat` | The same commands as `!name` in a chat message, with a prefix or a mention of the bot |
| `endpoint` | Takes commands and clicks from your web server, and lets in only what Discord has signed |
| `tasks` | Runs a function every few minutes, or each day at nine |
| `cache` | Remembers servers, channels, roles, threads, members or messages, as you choose |
| `sharding` | Splits a big bot between several connections, which look like one |
| `voice` | Plays and hears sound in a voice channel |
| `audio` | Turns a sound file into what `voice` plays |

Three parts need more packages than the others. Name them when you install Phobos:

```bash
uv add git+https://github.com/artyyykiwi/phobos --extra voice --extra audio
```

| Extra | You need it for |
| --- | --- |
| `http` | `endpoint`, which checks the signatures of Discord |
| `voice` | `voice` |
| `audio` | `audio` |

Coming next: plugins that reload while the bot runs, a typed method for every REST call, a class for every gateway event, and a `Bot` that puts it all together.

## Examples

| File | What it shows |
| --- | --- |
| [`ping.py`](examples/ping.py) | The bot from above |
| [`buttons.py`](examples/buttons.py) | A button, a menu, a form and pages |
| [`chat_alone.py`](examples/chat_alone.py) | Chat commands |
| [`parts_alone.py`](examples/parts_alone.py) | Only the gateway and REST, without commands |
| [`endpoint_alone.py`](examples/endpoint_alone.py) | A slash command over HTTP, without a gateway connection |
| [`voice_alone.py`](examples/voice_alone.py) | A sound file in a voice channel |

## Work on Phobos

You need [uv](https://docs.astral.sh/uv/). It creates the virtual environment and installs the exact versions from `uv.lock`. Run this once, and again after you pull:

```bash
uv sync --all-extras
```

Run the full check before you call any work done:

```bash
uv run ruff format . && uv run ruff check . && uv run mypy && uv run pyright && uv run lint-imports && uv run pytest -q
```

<details>
<summary>Run the tests on every supported version of Python</summary>

```bash
(set -e; for version in 3.12 3.13 3.14; do uv run --isolated --all-extras --python $version pytest -q; done)
```

</details>

<details>
<summary>Compare the models with Discord's documentation</summary>

The classes in `phobos.models` are written by hand. A script compares them with Discord's documentation and its API description. It lists every missing field, wrong type and forgotten object:

```bash
git clone --depth 1 https://github.com/discord/discord-api-docs ../discord-api-docs
git clone --depth 1 https://github.com/discord/discord-api-spec ../discord-api-spec
uv run python tools/compare_models --docs ../discord-api-docs --api ../discord-api-spec
```

[`tools/discord_objects.toml`](tools/discord_objects.toml) says which class stands for which object. When Phobos differs on purpose, the reason is there too.

</details>

## License

[MIT](LICENSE). Phobos is not made or supported by Discord.
