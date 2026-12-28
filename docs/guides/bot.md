# The bot

A [`bot.Bot`][phobos.bot.Bot] is your whole bot in one object. It connects to Discord, calls your functions when something happens, tells Discord which commands you have, and cleans up at the end.

## The smallest bot

```python title="bot.py"
from phobos import bot

app = bot.Bot()


@app.command()
async def ping(context: bot.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


app.run()
```

Every bot has these three steps:

1. `bot.Bot(...)` makes the bot. Nothing connects yet.
2. `@app.command()` and its relatives add your functions.
3. `app.run()` connects, and runs until you stop the bot. So it has to be the last line. Nothing below it runs while the bot is online.

The name `app` is free, but all pages here use it. The name `bot` is taken already, because it is the part that you import.

The token comes from the environment variable `DISCORD_TOKEN`, and not from the file. [Your first bot](../tutorial/first-bot.md#7-start-it) shows how to set it. If your variable has another name, pass the token on: `bot.Bot(os.environ["MOON_TOKEN"])`.

`bot.Context` is the same class as `interactions.Context`. So a small bot needs only one import.

## What you can choose

All settings have a good default. You write only what you want to change:

```python
app = bot.Bot(
    intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT,
    prefix="!",
)
```

| Setting | What it does | Without it |
| --- | --- | --- |
| `intents` | which events Discord sends you, see [Intents](intents.md) | all that need no permission |
| `presence` | [what people see below the name](#show-what-the-bot-is-doing) | the bot is online, and does nothing |
| `cache` | what the bot remembers, see [Cache](cache.md) | nothing |
| `prefix` | makes your commands work in messages such as `!ping`, see [Chat commands](chat-commands.md) | only slash commands |
| `checks`, `hooks` | run for every command, button and form, see [Permissions and checks](permissions-and-checks.md) | none |
| `logs` | how much the log shows | `"INFO"` |
| `banner` | whether a moon appears at the start | `True` |
| `upload_commands` | whether Discord gets your commands by itself, see [Commands](commands.md#when-discord-gets-your-commands) | `True` |
| `gateway_client`, `rest_client` | [clients of your own](#use-a-client-of-your-own) | the bot makes both |

## What the bot has

You add things with the methods of `app`: `listen`, `command`, `button`, `every` and so on. Each one has its place in another guide:

| You want to | You write | Guide |
| --- | --- | --- |
| hear an event | `@app.listen()`, `app.add_listener(...)`, `app.subscribe(...)` | [Events](events.md) |
| add a command | `@app.command()`, `@app.user_command(...)`, `@app.message_command(...)`, `app.add(...)` | [Commands](commands.md) |
| answer a button or a form | `@app.button(...)`, `@app.menu(...)`, `@app.form(...)`, `app.add_component(...)` | [Buttons, menus and forms](components.md) |
| do something again and again | `@app.every(...)`, `@app.daily(...)`, `@app.scheduled(...)`, `app.add_timer(...)` | [Timers](timers.md) |
| give your functions a database | `app.share(...)` | [Shared values](shared-values.md) |
| wait for one event, or for several | `app.wait_for(...)`, `app.stream(...)` | [Events](events.md#wait-for-the-next-event) |
| do something in the background | `app.spawn(...)` | [below](#do-something-in-the-background) |
| play a song in a call | `app.join_call(...)` | [Voice](voice.md) |
| put commands into a group | `app.group(...)`, `app.add(...)` | [Commands](commands.md) |
| answer when a command fails | `@app.handles_errors` | [Errors and logging](errors-and-logging.md#handle-an-error-yourself) |

`app.subscribe` and all methods with `add` in their name return a function. Call it, and the thing is gone again.

The parts of the bot are attributes. You need them inside your functions:

| Attribute | What it is |
| --- | --- |
| `app.rest` | all calls that you can make to Discord, see [REST calls](rest.md) |
| `app.me` | the user account of the bot itself |
| `app.gateway` | the connection that brings the events. It also changes the status of the bot |
| `app.latency` | how many seconds Discord needs for an answer on this connection. It is `nan`, which means "not a number", until the first one has come |
| `app.is_connected` | whether the connection stands right now |
| `app.dispatcher` | gives the events to your functions |
| `app.commands`, `app.components` | every command, button and form of the bot |
| `app.plugins` | loads and unloads [plugins](plugins.md) |

This timer writes into a channel. Nobody has asked for anything, so there is no `context`, and it uses `app.rest`:

```python
NEWS_ID = 1100000000000000000  # The ID of a channel of yours.


@app.daily(datetime.time(8, tzinfo=datetime.UTC))
async def greet() -> None:
    await app.rest.send_message(NEWS_ID, "Good morning.")
```

## Do something in the background

A command that waits for ten minutes is no problem, because everything else goes on. But sometimes the work should go on after the command, or start later. `app.spawn` runs it beside everything else:

```python
async def wake(person: models.User) -> None:
    await person.send("Wake up!")


@app.command()
async def nap(context: bot.Context) -> None:
    """Sleep for 20 minutes."""
    app.spawn(wake(context.user), after=20 * 60)
    await context.respond("Sleep well.")
```

`after` is a number of seconds or a `datetime.timedelta`. Without it, the work starts at once. An error goes to the log, and when the bot ends, the work is cancelled. It is only in memory, so a restart forgets it. For everything longer, [write it down](timers.md#once-but-later).

In a plugin, take [`scope.spawn`](plugins.md#open-something-and-close-it-again). Then the work also ends when the plugin unloads.

## Do something before it connects

A bot often has to load plugins or open a database first. Give `app.run` a function for that:

```python title="bot.py"
from phobos import bot

app = bot.Bot()


async def prepare() -> None:
    account = await app.rest.get_current_user()
    print("I am", account.username)


app.run(prepare)
```

`app.run` waits until `prepare` is done, and connects after that. If `prepare` fails, the bot does not connect at all. This is also the place to load your [plugins](plugins.md), with `await app.plugins.load_folder("features")`.

In `prepare`, `app.rest` works already. `app.me` does not, because Discord sends the account of the bot only after it has connected.

For something that needs the servers, take the event [`bot.Started`][phobos.bot.Started]. It comes once, when the bot is online and knows where it is:

```python
@app.listen()
async def count_servers(event: bot.Started) -> None:
    print(f"Online in {len(event.guild_ids)} servers")
```

## Run it inside a program of your own

`app.run()` starts an event loop, which is the thing that runs all `async` code. If your program has a loop already, or if you want an `async with` around the bot, use `await app.start()`:

```python title="bot.py"
import asyncio

import aiohttp

from phobos import bot
from phobos import logs
from phobos import shared

app = bot.Bot()


@app.command()
async def website(
    context: bot.Context,
    web: shared.Shared[aiohttp.ClientSession],
) -> None:
    """See whether my website works."""
    async with web.get("https://example.com") as page:
        works = page.ok
    await context.respond("It works." if works else "It is broken.")


async def main() -> None:
    logs.setup()
    async with aiohttp.ClientSession() as web:
        app.share(aiohttp.ClientSession, web)
        await app.start()


asyncio.run(main())
```

The session is open as long as the bot runs, and Python closes it afterwards. [Shared values](shared-values.md) explains the parameter `web`.

`app.start()` does less than `app.run()`:

| | `app.run()` | `app.start()` |
| --- | --- | --- |
| connects, and cleans up at the end | yes | yes |
| sets up the log | yes | no, call `logs.setup()` yourself |
| shows the moon | yes | no |
| ends calmly after Ctrl+C | yes | yes, with a traceback of Python |
| ends calmly when the system stops it | yes | no |

`start` returns when the bot has ended. To end it from your own code, call `app.stop()`:

```python
async def run_for_an_hour() -> None:
    asyncio.get_running_loop().call_later(3600, app.stop)
    await app.start()
```

If you cancel the task in which `start` runs, the bot ends in the same way.

## What happens at the start

1. Phobos opens the client for REST, and looks for mistakes that it can see without Discord. A function for an event that can never come, or a group without commands: all of them stand in one error, and the bot does not connect.
2. Your `prepare` runs. After it, Phobos looks again, because a plugin may have brought new commands. From now on, a database that nobody shared is a mistake too.
3. The [timers](timers.md) start, also those of plugins.
4. The bot connects. Discord sends the event `Ready`, and then a `GuildCreate` for each server. (Discord's code calls a server a guild.)
5. Discord gets your commands. If they change while the bot runs, it gets them again.
6. All servers have come, so your functions for `bot.Started` run. If a server is missing, the bot does not wait longer than 10 seconds for the next one.

The log shows most of it:

```text
2026-12-27 12:31:05 INFO    phobos.bot       Phobos 0.0.4 on Python 3.14.6
2026-12-27 12:31:05 INFO    phobos.gateway   Connecting to Discord
2026-12-27 12:31:06 INFO    phobos.gateway   Connected to Discord
2026-12-27 12:31:06 INFO    phobos.bot       Online as my-bot in 1 server
2026-12-27 12:31:06 INFO    phobos.bot       Uploaded 1 command
```

If the connection breaks later, the bot connects again by itself. You do not have to do anything. [Sessions](../how-it-works/sessions.md) explains how that works.

## Stop it

Press Ctrl+C in the terminal. Programs that look after a bot on a server, such as systemd and Docker, send it the signal SIGTERM, and that does the same. Then the bot does this, in this order:

1. The timers stop.
2. The plugins unload, and close what they have opened.
3. Functions that still work on an event or a command get 5 seconds. After that, Phobos cancels them.
4. What you have started with `app.spawn` is cancelled. It gets 5 seconds to clean up.
5. The bot leaves the gateway, and people see it as offline.
6. The REST client closes.

Are you in a hurry? Wait a second and press Ctrl+C again. Phobos then cancels everything at once, and some work is not done.

`app.run()` returns after all this. So the line below it is a good place for your own goodbye.

A command can stop the bot too, with `app.stop()`. It returns at once, and the command can still finish its work:

```python
OWNER_ID = 1100000000000000000  # Your own user ID.


@app.command(ephemeral=True, checks=[hooks.OnlyFor(OWNER_ID)])
async def shutdown(context: bot.Context) -> None:
    """Stop the bot."""
    await context.respond("Good night.")
    app.stop()
```

Do not leave out the [check](permissions-and-checks.md). It answers "This is not for you." to everybody else. Without it, anybody could stop your bot.

A bot object works for one start. If you want to start again in the same program, make a new one.

## Show what the bot is doing

The colored dot and the text below the name of a bot are its presence. This is the one from the start:

```python title="bot.py"
from phobos import bot
from phobos import gateway

app = bot.Bot(presence=gateway.playing("chess"))

app.run()
```

People see "Playing chess". There is a function for each kind:

| You write | People see |
| --- | --- |
| `gateway.playing("chess")` | Playing chess |
| `gateway.watching("the stars")` | Watching the stars |
| `gateway.listening("jazz")` | Listening to jazz |
| `gateway.competing("a race")` | Competing in a race |
| `gateway.streaming("chess", url="https://www.twitch.tv/...")` | Streaming chess, with a link |
| `gateway.saying("Taking a break")` | only your text |

While the bot runs, `update_presence` changes it. `status=` is the color of the dot:

```python
@app.command()
async def rest_now(context: bot.Context) -> None:
    """Let the bot take a break."""
    await app.gateway.update_presence(
        gateway.saying("Taking a break", status=models.Status.IDLE)
    )
    await context.respond("Good idea.")
```

The reference has [all states][phobos.models.Status]. For the dot alone, write `gateway.Presence(status=models.Status.DND)`. Discord allows 5 changes in 20 seconds. If there are more, Phobos sends only the newest one, a little later.

## Use a client of your own

The bot makes two clients: `app.gateway` for the events, and `app.rest` for the calls. You can make them yourself and pass them in. This is useful in three cases:

- You want a setting that the bot does not have, such as `compress=False` of the gateway client.
- Your bot is in very many servers and needs several connections. Then `gateway_client` is a `sharding.ShardedGateway`, see [Sharding](sharding.md).
- A test should talk to another address.

The intents and the presence then belong to the gateway client, so leave them out of the bot. Do not open the clients. The bot opens and closes them.

## The log and the moon

`app.run()` sets up a log in your terminal, and in color if the terminal can show it. You can change both:

```python
quiet = bot.Bot(logs="WARNING", banner=False)
everything = bot.Bot(logs="DEBUG")
nothing = bot.Bot(logs=None)
```

The moon appears only in a terminal, and only when Phobos has found no mistake. So it never gets into a file.

If your program sets up a log of its own before `app.run()`, Phobos leaves it alone. That is also how you write the log [into a file](errors-and-logging.md#into-a-file).

A log of Phobos never shows the token or what people write. [Errors and logging](errors-and-logging.md) has more about it.

## Try your bot without Discord

A test can call your commands directly, without a connection. Put them into a file of their own for that, because a test that imports `bot.py` would start the bot. [Testing](testing.md#the-smallest-test) shows how.

If you want to keep everything in one file, put `app.run()` below this `if`. It is true only when you start the file itself:

```python
if __name__ == "__main__":
    app.run()
```

The file still reads the token, also in a test. Any word in `DISCORD_TOKEN` is enough there, because nothing connects.

`app.check()` looks for the same mistakes as `app.run()`, but it never connects. So a test can tell you that the bot would start:

```python
async def test_the_bot_can_start() -> None:
    await app.check()
```

If your bot has a function `prepare`, write `app.check(prepare)`. It really runs, but what it asks of Discord fails, and no timer runs. If it calls `app.stop()`, the check ends without an error. After the check, its plugins are unloaded again.

## What goes wrong

### `The bot has no token. Set the environment variable DISCORD_TOKEN, or write bot.Bot(token).`

The terminal in which you start the bot does not know the token. Set the variable [in the same terminal](../tutorial/first-bot.md#7-start-it), and start the bot again. Is the token in a file `.env`? Phobos does not read it, but uv does: `uv run --env-file .env bot.py`.

### `KeyError: 'DISCORD_TOKEN'`

This is the same mistake. It looks like this if the file has `os.environ["DISCORD_TOKEN"]` in it, because then the error is from Python.

### `The token is missing, or it has a space or a line break in it. Check DISCORD_TOKEN.`

The variable is there, but what is in it cannot be a token. It is empty, or you have copied a space with it. Copy the token again.

### `Discord closed the gateway with 4004. The token is wrong. Copy it again from the developer portal.`

It looks like a token, but Discord does not know it. Most of the time somebody has pressed **Reset Token**, and the old one has stopped working.

### `This bot has nothing to do. Write app.run() below all handlers and commands, as the last line`

This is a warning in the log. The bot is online, but nothing was added before `app.run()`. Your functions stand below that line, so Python has not reached them yet. Move `app.run()` to the end of the file.

### `app.run() takes the function that prepares the bot, but this is a text.`

You have written the token into `app.run(...)`, as other libraries want it. Phobos wants it one step earlier, in `bot.Bot(token)`.

### `app.run() starts an event loop, but one runs already.`

You have called `app.run()` inside an `async def`, or in a notebook. Write `await app.start()` there.

### `The bot does not know its own account yet, because Discord sends it after connecting.`

You have used `app.me` in `prepare`, or outside of any function. Move it into a command or into a function for an event. In `prepare`, `await app.rest.get_current_user()` gives you the same account.

### `prepare prepares the bot, so write it with async def.`

The function that you gave to `app.run` is a normal `def`. Write `async def`.

### `What prepares the bot must be a function. Write lambda: in front of it`

You have called the function yourself, as in `app.run(prepare())`. Leave out the brackets. If you want to pass something, write `app.run(lambda: prepare("features"))`.

### `The bot and its gateway_client have different intents. Leave out the intents of the bot.`

Both have intents, and Phobos cannot know which ones you want. Give them only to the gateway client.

### `A bot works for one start only. Make a new Bot for each one.`

You have started the same object twice, for example in a loop that should start it again after an error. You do not need such a loop for a lost connection, because Phobos connects again by itself. If the whole program should start again after a crash, leave that [to the system](../tutorial/running-it.md).

--8<-- "help.md"

## Next

- [Events](events.md) shows every way to hear what happens in a server.
- [Commands](commands.md) has everything about slash commands.
- [Inside Phobos](../how-it-works/phobos-inside.md) follows an event through the parts of the bot.
