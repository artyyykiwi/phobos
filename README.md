<p align="center">
  <img src="https://raw.githubusercontent.com/artyyykiwi/phobos/main/assets/banner.png" alt="Phobos: an async Discord framework for Python. One package, every part works alone." width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-55dd99?labelColor=0a0404" alt="Python 3.12, 3.13 and 3.14">
  <img src="https://img.shields.io/badge/typed-mypy%20%2B%20pyright%20strict-55dd99?labelColor=0a0404" alt="Typed, and checked by mypy and pyright in strict mode">
  <a href="https://github.com/artyyykiwi/phobos/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-55dd99?labelColor=0a0404" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/status-being%20written-dd88cc?labelColor=0a0404" alt="Being written">
  <a href="https://discord.gg/cQVMqGJdb"><img src="https://img.shields.io/badge/discord-join%20the%20server-dd88cc?logo=discord&logoColor=white&labelColor=0a0404" alt="Join the Discord server"></a>
</p>

Phobos is an async Discord framework for Python. Build a whole bot with it, or take only the part you need: the gateway, REST, voice, or a single webhook.

> **Phobos is still young.** No name goes away without a warning one version earlier. Its tests use a fake Discord server. With the real Discord, only the start has been tried: it logs in, reads, stays connected and comes back after a lost connection. Commands, messages, voice and the login for websites have not been tried there yet.

## Install

Phobos needs Python 3.12 or newer. In a new folder, run `uv init` first:

```bash
uv add phobos-discord
```

With pip, use `pip install phobos-discord`. In your code, the name is only `phobos`. The package called `phobos` on PyPI is a different project, so do not install both.

## Documentation

The [documentation](https://phobos.artykiwi.dev/) starts with [your first bot](https://phobos.artykiwi.dev/tutorial/first-bot/), and it explains [how Discord works](https://phobos.artykiwi.dev/how-it-works/), also [how sound gets into a call](https://phobos.artykiwi.dev/how-it-works/voice/start/). If you know another library, there is a page for [discord.py](https://phobos.artykiwi.dev/coming-from-discordpy/), [hikari](https://phobos.artykiwi.dev/coming-from-hikari/), [discord.js](https://phobos.artykiwi.dev/coming-from-discordjs/) and [JDA](https://phobos.artykiwi.dev/coming-from-jda/). The [reference](https://phobos.artykiwi.dev/reference/) has every class and function, and [this page](https://phobos.artykiwi.dev/troubleshooting/) helps when something does not work.

## A whole bot

You need a bot that is in one of your servers. [Discord's guide](https://docs.discord.com/developers/quick-start/getting-started) shows how to create one, copy its token and add it to a server. Put the token into the environment variable `DISCORD_TOKEN`, save this as `bot.py`, and start it with `uv run bot.py`. Then write `/ping` in that server, or mention the bot.

```python
from phobos import bot
from phobos import events

app = bot.Bot()


@app.listen()
async def greet(event: events.MessageCreate) -> None:
    """Answers a person who mentions the bot."""
    if not event.author.bot and app.me in event.mentions:
        await event.respond("Pong!")


@app.command()
async def ping(context: bot.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


app.run()
```

That is all. `bot.Bot()` takes the token from `DISCORD_TOKEN`, so it is never in your file. `app.run()` is the last line, because it runs until you press Ctrl+C. It uploads your commands, answers everybody at the same time, and says goodbye properly at the end.

The terminal shows a small moon, and below it a log of what the bot does:

```text
         :-=++**#
      ..:==+*##%%%%%@
    ...:::-=###%%@@@@@@     phobos 0.0.4
  ...-**=:...=@%%@@@@@@     an async discord framework for python
  ...@@%#=:...#%%%@@@@@
  ...-#%#+-:.-####%@@@%     python   3.12.3
   .....--::=+-+*=.=%%#     system   Linux x86_64
    ......:-==-*@%=:#*      docs     phobos.artykiwi.dev
      .....::----===+       code     github.com/artyyykiwi/phobos
        .......::-

2026-12-27 12:31:05 INFO    phobos.gateway   Connecting to Discord
2026-12-27 12:31:06 INFO    phobos.bot       Online as kiwi in 3 servers
```

To see more, write `bot.Bot(logs="DEBUG")`. To see neither, write `logs=None, banner=False`. If your program sets up `logging` itself, Phobos leaves it as it is.

Discord sends such a bot every event that needs no permission. For the others, turn them on in Discord's developer portal and add them with `intents=`. If you listen to an event that could never arrive, the bot does not start, and the error says what to change.

When the bot grows, give each feature its own file. This loads all of them, and `await app.plugins.reload("reports")` reads one again while the bot runs. [`my_bot`](https://github.com/artyyykiwi/phobos/blob/main/examples/my_bot/__main__.py) is a complete example:

```python
app.run(lambda: app.plugins.load_folder("my_bot.plugins"))
```

## Do things in a server

What comes from Discord can also act. A server creates roles, a member gets one, and a message gets a reply:

```python
async def promote(
    guild: models.Guild, member: models.Member, message: models.Message
) -> None:
    role = await guild.create_role(name="Mods", hoist=True, reason="More help")
    await member.add_role(role)
    await message.reply(f"{member} is a moderator now.")
```

Events, commands, the cache and `app.rest` all give you such objects. In a command, `await context.fetch_guild()` returns the server, and a parameter `member: models.Member` asks people for a member. Your editor lists what each object can do. `app.rest` itself has every call that a bot can make.

## Write it your way

A command can be a function or a class. Discord gets the same command from both, so choose one. Add it with `app.add(roll)` or `app.add(Roll())`. With `@app.command()` above the function, you do not even need that. `Annotated[int, "How many sides"]` is enough for an option, and `commands.integer` can also set limits.

```python
import random
from typing import Annotated

from phobos import bot
from phobos import commands


@commands.command()
async def roll(
    context: bot.Context,
    sides: Annotated[int, commands.integer("How many", min_value=1)] = 6,
) -> None:
    """Roll a die."""
    await context.respond(f"You rolled {random.randint(1, sides)}.")


class Roll(commands.Command):
    name = "roll"
    description = "Roll a die"
    sides = commands.integer("How many", min_value=1, default=6)

    async def run(self, context: bot.Context) -> None:
        await context.respond(f"You rolled {random.randint(1, self.sides)}.")
```

Events have even more styles, and [`every_style.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/every_style.py) shows all of them.

With `bot.Bot(prefix="!")`, the same command also answers `!roll 20` in a message. In a server, that needs the Message Content Intent. A mention works without it, such as `@YourBot roll 20`.

You can test a command without Discord and without a token:

```python
async def test_roll() -> None:
    answers = await testing.run(Roll(), sides=1)
    assert answers[0].content == "You rolled 1."
    assert await testing.say("!roll 1", Roll()) == ["You rolled 1."]
```

## Take only what you need

`Bot` is made of parts that you can use without it. Each one is an ordinary object. This is the gateway alone, inside any async function:

```python
async with gateway.GatewayClient(token, intents=wanted) as client:
    async for event in client:
        if isinstance(event, events.MessageCreate):
            print(event.author.username, "wrote", event.content)
```

A webhook needs no bot, only its URL. With it you can send messages, and change or delete them later. Keep that URL as secret as a password, because anyone who has it can post in the channel:

```python
async with restful.WebhookClient(url) as hook:
    await hook.send("Build 42 passed")
```

A website can let people [log in with Discord](https://phobos.artykiwi.dev/guides/login/). That needs no bot either, and it works with any web framework:

```python
login = oauth.WebLogin(discord, key=os.environ["COOKIE_KEY"])
begun = login.start(cookie_header, return_to="/settings")
done = await login.finish(cookie_header, query)
print(done.user.display_name, "is here")
```

## What you can count on

- **No accidental `@everyone`.** When your bot repeats what someone wrote, it never pings `@everyone` or a role, unless you allow it. Only `rest.request(...)`, for calls that Phobos does not know, sends your data exactly as you wrote it.
- **Your token stays secret.** Phobos never writes it into a log or an error.
- **Buttons survive a restart.** Buttons, menus and forms carry their data in the message, so an old one still works.
- **Mistakes show up early.** A wrong name, an unknown type or a missing description raises an error when you add the command, not when someone uses it. What is missing between two parts stops the bot before it connects. The error says how to fix it.
- **A lost connection comes back.** The gateway connects again and asks Discord for the events from the time in between. If Discord has ended the session by then, a new one starts with another `Ready`.
- **Discord's limits are kept.** Phobos waits when it has to, for each route and for all calls of one `RESTClient`. So use one client for the whole bot.
- **Voice is always end-to-end encrypted.** In a call without encryption, Phobos plays and hears nothing, and says so in the log.

## The parts

| Part | What it does |
| --- | --- |
| `bot` | Puts all the others together, and starts and ends them in the right order |
| `gateway` | Connects, stays connected, and yields all 79 events of Discord as typed objects |
| `restful` | Sends messages, and has a typed method for every other call that a bot can make, within Discord's limits |
| `models` | Every object that Discord sends, as a typed class with methods such as `guild.create_role` |
| `layouts` | Builds embeds, polls and layouts, and checks them before they leave |
| `markdown` | Shows text that people wrote as it is, writes times and links, and splits what is too long |
| `listeners` | Sends events to your functions and classes, in any of six styles |
| `commands` | Slash commands and right clicks, as classes or functions, with checks and cooldowns. A slow command shows "thinking" by itself |
| `components` | Buttons, menus, forms and pages that still work after a restart |
| `chat` | The same commands as `!name` in a chat message, with a prefix or a mention of the bot |
| `oauth` | Lets people log in to your website with Discord, keeps their tokens fresh, and makes calls for them |
| `endpoint` | Answers commands and clicks over HTTP, without a gateway connection, and takes webhook events. It checks that everything really comes from Discord |
| `tasks` | Runs a function every few minutes, or each day at nine |
| `plugins` | Loads a whole feature from a file, and unloads or reloads it while the bot runs |
| `cache` | Remembers servers, channels, roles, threads, members, messages or voice states, as you choose, and says how it was before a change |
| `sharding` | Splits a big bot between several connections, which look like one |
| `voice` | Plays and hears sound in a voice channel |
| `audio` | Turns a sound file into what `voice` plays |
| `settings` | Reads a TOML file into a typed class, without showing the token |
| `logs` | Shows a readable log in the terminal, in color. `app.run()` does it for you, and without `Bot` you call `logs.setup()` |
| `testing` | Runs your commands in a test, as if a person had used them |

Three parts need more packages than the others. Add their extras when you install Phobos:

```bash
uv add "phobos-discord[voice,audio]"
```

| Extra | You need it for |
| --- | --- |
| `http` | `endpoint` |
| `voice` | `voice` |
| `audio` | `audio` |

## Examples

These files show how the parts work together:

| File | What it shows |
| --- | --- |
| [`ping.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/ping.py) | The bot from above |
| [`every_style.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/every_style.py) | Every way to hear an event and to write a command, in one bot |
| [`my_bot`](https://github.com/artyyykiwi/phobos/blob/main/examples/my_bot/__main__.py) | A bot with settings and one file for each feature. Start it with `python -m my_bot` |
| [`moderation.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/moderation.py) | Mutes people, and keeps a log of messages that somebody changed or deleted |
| [`music.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/music.py) | Plays songs from a folder in a voice channel, with a queue and buttons |
| [`buttons.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/buttons.py) | A button, a menu, a form and pages, without `Bot` |
| [`chat_alone.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/chat_alone.py) | Chat commands, without `Bot` |
| [`parts_alone.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/parts_alone.py) | Only the gateway and REST, without commands |
| [`endpoint_alone.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/endpoint_alone.py) | A slash command over HTTP, without a gateway connection |
| [`webhook_events_alone.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/webhook_events_alone.py) | Hears over HTTP who adds an app and who buys something, without a bot |
| [`website.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/website.py) | A website where people log in with Discord, without a bot |
| [`plugins_alone.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/plugins_alone.py) | Two plugins, one with functions and one as a class, without `Bot` |
| [`voice_alone.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/voice_alone.py) | A sound file in a voice channel, without `Bot` |

## Get help

Do you have a question, or an idea for Phobos? Come to the [Discord server](https://discord.gg/cQVMqGJdb). If something is broken, you can also [open an issue](https://github.com/artyyykiwi/phobos/issues). Never post your token, also not in a picture of your code.

## Work on Phobos

[Help with Phobos](https://phobos.artykiwi.dev/contributing/) explains how to report a mistake and how to send a change. You need [uv](https://docs.astral.sh/uv/). It creates the virtual environment and installs the exact versions from `uv.lock`. Run this once, and again after you pull:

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

## License

[MIT](https://github.com/artyyykiwi/phobos/blob/main/LICENSE). Phobos is not made or supported by Discord.
