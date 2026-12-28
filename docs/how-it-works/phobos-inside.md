# Inside Phobos

You can build a bot without this page. It is for two kinds of people: those who want to know what runs before they trust it with a token, and those who want to change it. It shows the parts, the way of an event through them, and what happens when something breaks.

Everything here can be checked. The code is [on GitHub](https://github.com/artyyykiwi/phobos/tree/main/src/phobos), and the names on this page are the names in the code.

## The parts

Phobos is one package with thirty-one parts. Each part has one job, and you can use each one without the parts above it. The drawing shows them in eleven layers. A part may use what is below it, and nothing else. In the table, the names lead to the guides.

<figure class="diagram">
--8<-- "docs/assets/diagrams/parts-layers.svg"
</figure>

| Part | Its job |
| --- | --- |
| [`bot`](../guides/bot.md) | puts the other parts together, starts them and stops them |
| [`testing`](../guides/testing.md) | uses commands without Discord |
| [`settings`](../guides/settings.md) | reads settings from files and from the environment |
| [`plugins`](../guides/plugins.md) | loads, unloads and reloads features |
| [`sharding`](../guides/sharding.md) | runs several connections to the gateway |
| [`cache`](../guides/cache.md) | remembers servers, channels and members |
| [`chat`](../guides/chat-commands.md) | makes commands out of messages such as `!ping` |
| [`commands`](../guides/commands.md), [`components`](../guides/components.md) | find the right command, button, menu or form, and run it |
| [`hooks`](../guides/permissions-and-checks.md) | checks, cooldowns, and what runs around a command |
| [`gateway`](../guides/gateway-alone.md) | holds the connection that brings events |
| [`restful`](../guides/rest.md) | makes calls to Discord and waits for its limits |
| [`oauth`](../guides/login.md) | lets people log in with Discord, and renews their tokens |
| [`voice`](../guides/voice.md) | sends and receives sound |
| [`listeners`](../guides/events.md) | gives each event to the functions that want it |
| `interactions` | answers commands and clicks |
| [`endpoint`](../guides/http-endpoint.md) | gets commands over HTTP instead of the gateway |
| `signatures` | reads the parameters of your functions |
| `callables` | answers small questions about a function, such as whether it is `async` |
| [`layouts`](../guides/layouts.md) | what you send: messages, embeds, files |
| [`events`](../guides/events.md), [`options`](../guides/commands.md#options) | the classes for events, and for the options of commands |
| [`models`](../guides/models.md) | the classes for users, servers, messages and so on |
| [`shared`](../guides/shared-values.md) | gives your functions a database, or any other value |
| [`markdown`](../guides/layouts.md#names-times-and-markdown) | writes links, times and code into a text |
| [`errors`](../guides/errors-and-logging.md) | the exceptions of Phobos |
| [`logs`](../guides/errors-and-logging.md#the-log) | makes the log easy to read in a terminal |
| [`intents`](../guides/intents.md) | which kinds of events you want |
| [`permissions`](../guides/permissions-and-checks.md#look-at-permissions-in-your-code) | what somebody may do, and how to work that out |
| [`tasks`](../guides/timers.md) | timers |
| [`audio`](../guides/voice.md#what-it-can-play) | turns sound files into small pieces |

### The rule of the layers

Parts in the same layer do not know each other. `gateway` never imports `restful`, and `voice` knows neither of them. So you can take one out and use it alone, and a mistake in one cannot break the other.

A tool checks this rule, and nobody has to remember it. The list of layers stands in [pyproject.toml](https://github.com/artyyykiwi/phobos/blob/main/pyproject.toml), and this command reads every import in the package:

```bash
uv run lint-imports
```

A new part that is not in the list is an error too. Another test loads each single file of Phobos in a fresh Python, and looks which packages come along. If `gateway` loaded the package for sound, that test would fail.

### How parts meet

A command has to answer, and answers go over REST. Yet `commands` never imports `restful`, although the rule would allow it. It only says what it needs: "give me an object with these five calls." In Python this is a `Protocol`, a class that describes other classes. [`interactions.AnswerCalls`][phobos.interactions.AnswerCalls] is such a description. [`restful.RESTClient`][phobos.restful.RESTClient] fits, and so does a small class of your own in a test.

Someone must bring the pieces together, and that is all that `bot` does. It uses only what you can use too. This is a whole bot without `bot`. Start it, and `/ping` answers:

```python title="small_bot.py"
"""A bot, made by hand out of its parts."""

import asyncio
import os

from phobos import commands
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import interactions
from phobos import listeners
from phobos import restful


@commands.command()
async def ping(context: interactions.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


async def main() -> None:
    """Joins the parts, and runs until somebody stops it."""
    token = os.environ["DISCORD_TOKEN"]
    wanted = intents.Intents.GUILDS
    async with (
        restful.RESTClient(token) as rest,
        gateway.GatewayClient(token, intents=wanted) as client,
    ):
        registry = commands.CommandRegistry(rest)
        registry.add(ping)
        dispatcher = listeners.Dispatcher()
        dispatcher.subscribe(events.InteractionCreate, registry.handle)
        async for event in client:
            if isinstance(event, events.Ready) and event.application:
                await rest.set_commands(
                    event.application.id, registry.payload()
                )
            dispatcher.dispatch(event)


asyncio.run(main())
```

After Ready, it uploads the command, so that people see it in Discord. `Intents.GUILDS` asks for the events about servers, because Discord's code calls a server a *guild*.

A real [`bot.Bot`][phobos.bot.Bot] does the same, and more around it: it uploads the commands only when they have changed, looks for mistakes before it connects, loads plugins, runs timers, and stops in the right order.

### What comes from others

Phobos needs two packages: `aiohttp` for the connections to Discord, and `msgspec` for JSON, the text format of Discord's data. Everything else is an extra, and you install only what you use.

| Extra | Brings | For |
| --- | --- | --- |
| `voice` | `davey`, `pynacl` | calls, and their encryption |
| `audio` | `av` | reading sound files |
| `http` | `pynacl` | proving that a request over HTTP is from Discord |
| `test` | `pytest` and three more | running the tests of Phobos |

Phobos has no encryption of its own. `davey` and `pynacl` do that work.

## The way of an event

Somebody writes a message in your server. What happens until your function runs?

<figure class="diagram">
--8<-- "docs/assets/diagrams/event-way.svg"
</figure>

1. **The WebSocket** is the open line to Discord, which [The gateway](gateway.md) explains. Bytes arrive on it. Discord has compressed them, so Phobos unpacks them first.
2. **The frame** is one message from this line. It is like an envelope: on it stand the kind, the number of the event, and its name, such as `MESSAGE_CREATE`. The content stays closed for now. Phobos remembers the number, because it needs it when [the connection breaks](sessions.md).
3. **The event** is made from the content. The name says which class it gets. `MESSAGE_CREATE` becomes [`events.MessageCreate`][phobos.events.MessageCreate]. An event that Phobos does not know yet becomes [`events.UnknownEvent`][phobos.events.UnknownEvent] with its raw content, so a new feature of Discord does not break an old bot. If a known event cannot be read, the log says which field was wrong, and the next event goes on.
4. **The inbox** holds events that nobody has taken yet. In a bot it is nearly always empty, because the dispatcher takes each event at once. It matters when you use the gateway alone and your own loop is slow. Then the events wait here, and the heartbeats go on. When 10,000 events wait, each new one pushes out the oldest. A warning in the log says so, and [`GatewayClient.dropped`][phobos.gateway.GatewayClient.dropped] counts them.
5. **The dispatcher** looks for the functions that want this event. Such a function is called a handler. It can also ask for a group, such as [`events.MessageEvent`][phobos.events.MessageEvent] for everything about messages. Every handler gets a task of its own.
6. **Your function** gets its shared values, such as a database, and runs.

Steps 1 to 6 together take less than a millisecond. That was measured with a small Discord on the same computer.

There are many ways to write a handler: a decorator, a class, a plugin. All of them end in one single call, [`Dispatcher.add`][phobos.listeners.Dispatcher.add]. All commands end in [`CommandRegistry.add`][phobos.commands.CommandRegistry.add]. So checks, hooks, plugins and reloading work the same for every style.

## One task for each handler

A task is a piece of work that can wait while others go on. `asyncio`, the part of Python behind `async` and `await`, looks after them. Phobos starts a task for each handler and each event, and it does not wait for any of them. That has a good side: when one handler waits ten seconds for a slow website, everybody else still gets their answers.

It also has a side that you must know: **a later event can be done first.** This program needs no Discord, so you can try it:

```python title="order.py"
"""Shows how the second event overtakes the first one."""

import asyncio

from phobos import events
from phobos import listeners
from phobos import testing

dispatcher = listeners.Dispatcher()


@dispatcher.listen()
async def answer(event: events.MessageCreate) -> None:
    """Works longer on the first message than on the second."""
    await asyncio.sleep(0.2 if event.content == "first" else 0.1)
    print(event.content)


async def main() -> None:
    """Sends two messages, and waits until both are done."""
    dispatcher.dispatch(testing.message("first"))
    dispatcher.dispatch(testing.message("second"))
    await dispatcher.finish()


asyncio.run(main())
```

```text
second
first
```

| What | Can you count on it? |
| --- | --- |
| Events reach the dispatcher in the order in which Discord sent them | yes |
| Handlers start in this order | yes, unless Phobos has to open a [shared value](../guides/shared-values.md) for them first |
| Handlers end in this order | no |
| One handler is done before the next one starts | no. At every `await`, another one can go on |
| Between two `await`, nobody else runs | yes |

Often the order does not matter. When it does, there are two ways. The short one is a lock. It lets the handlers in one by one, in the order in which they came:

```python
in_order = asyncio.Lock()


@app.listen()
async def count(event: events.MessageCreate) -> None:
    async with in_order:
        print("One at a time:", event.content)
```

This is not enough when the handler asks for a value that opens for each call, such as a connection to a database. Phobos opens the value before your function starts. If that takes longer for the first event, the second one gets the lock first.

The other way always keeps the order. One loop takes the events itself, and starts with the next one when it is done with the last. Somebody has to start this loop, and a plugin can do that with `scope.spawn`:

```python
async def follow() -> None:
    with app.dispatcher.stream(events.MessageCreate) as stream:
        async for event in stream:
            print("One at a time:", event.content)


class InOrder(plugins.Plugin):
    """Works on one message after the other."""

    name = "in-order"

    @override
    async def on_load(self, scope: plugins.Scope) -> None:
        scope.spawn(follow())
```

The loop ends with its first error, so catch errors inside of it. [The guide about plugins](../guides/plugins.md) shows how to load a plugin.

There is one more thing that you must know about tasks. They take turns, and a turn ends only at an `await`. A `time.sleep(5)` or a long calculation gives nobody else a turn, and then the whole bot stands still. Even its heartbeat stops, the sign for Discord that the bot is still there. Use `await asyncio.sleep(5)`, and `await asyncio.to_thread(...)` for heavy work.

## Where errors go

A mistake in one function must not stop the bot. It must not disappear either. So each error goes somewhere:

| Where it happens | Who hears about it |
| --- | --- |
| A handler of an event | the log, with the place in your code. All other handlers go on |
| A command, a button, a form | first its own error handler, then the one of the bot, then the log. The person reads "Something went wrong.", or that the bot lacks a permission |
| A check, or a wrong input | the person reads the text of the error. It is an answer and not a crash |
| A timer | the log. The timer runs again the next time |
| A job in the background, of a plugin or of `app.spawn` | the log |
| A call to Discord | your code, as an exception, where you wrote the `await` |
| A mistake before the start, such as a missing intent | [`errors.StartError`][phobos.errors.StartError] with a list of all mistakes. The bot does not connect |
| Discord refuses the bot for good, for example because of a wrong token | [`errors.GatewayClosedError`][phobos.errors.GatewayClosedError], and the bot ends |

The errors of Phobos are subclasses of [`errors.PhobosError`][phobos.errors.PhobosError]. A wrong argument can also be a `ValueError`, as everywhere in Python.

What Phobos writes into the log never holds the token, the text of a message, or what people entered into a command or a form. When a handler fails, the log names the function and the kind of the event, and shows the error of your code. So do not put secrets into the text of your own errors.

Each file writes under its own name, such as `phobos.gateway.connection`, so you can make one part louder than the others. A bot that starts with `app.run()` shows its log in the terminal by itself. Phobos changes nothing if your program has set up a log already.

[The guide about errors and logging](../guides/errors-and-logging.md) shows how to write handlers for errors.

## From start to end

The order in which a bot starts is chosen so that a mistake shows up early. It stops the other way round: what came in first goes out last.

1. The REST client opens. It makes no call yet. Phobos looks for mistakes that it can see already.
2. Your `prepare` function runs, if there is one. Most bots load their plugins here.
3. Phobos looks again, because a plugin may have brought something new: a value that nobody shares, an event that can never arrive, a command that Discord would refuse. After a mistake, it ends here. Nobody has seen the bot online.
4. The timers start, also those of the plugins.
5. The gateway connects, and events come in.
6. After Discord has said Ready, the commands are uploaded. Later, this happens again only when they have changed.
7. When all servers have come, the event [`bot.Started`][phobos.bot.Started] tells everybody, once.

And when somebody presses Ctrl+C or calls `app.stop()`:

1. No new events come in.
2. The timers stop, and the plugins unload.
3. Handlers that still run get 5 seconds to finish. The bot is online during this time, so they can still answer. After that they are cancelled, and get 5 seconds again to clean up.
4. The jobs of `app.spawn` are cancelled. A handler may have started one until now, so they come after the handlers.
5. The gateway says goodbye, and Discord shows the bot as offline at once.
6. The REST client closes last, because everything before it may need it.

## What a plugin leaves behind

Nothing. That is the promise, and this is how it is kept.

A plugin gets a [`plugins.Scope`][phobos.plugins.Scope]. Everything that it starts goes through this object: handlers, commands, buttons, timers, jobs in the background, open files and databases. For each thing, the scope writes down how to undo it.

**Loading** is all or nothing. First `on_load` runs, the method in which a plugin opens what it needs. When it is done, the handlers and commands of the class come in, all at the same moment. If anything fails, everything on the list is undone.

A handler that `on_load` itself adds through the scope works at once, while the rest still loads. So write the handlers into the class, or add them in the last lines of `on_load`. Then nobody ever sees half a plugin.

**Unloading** goes in three steps:

1. The doors close. From this moment, no new event, command or click reaches the plugin.
2. What already runs may finish, for up to 5 seconds. Then it is stopped. The handler for the errors of a stopped command runs after that, and it gets up to 5 seconds more. So it can still use the database and answer the person.
3. The rest ends, the newest first. Timers and jobs are cancelled. Files and connections close.

After that, the scope takes nothing new. A forgotten line that still wants to start a job gets [an error that says why](#what-goes-wrong). Python also forgets the file, so the next load reads it fresh from the disk.

**Reloading** first reads the new file while the old version still runs. If there is a mistake in it, the old one just goes on. If the new version breaks later, while it starts, Phobos loads the old one again.

One thing is outside of this: what a plugin does behind the back of its scope. If it calls `asyncio.create_task` itself or changes a variable in another file, nobody can undo that. [The guide about plugins](../guides/plugins.md) shows how to do it with the scope.

## How a model knows its client

An event brings objects: a member, a role, a channel. In Phobos these are *models*, and they are frozen. Nobody can change one after it was made, so two handlers that hold the same object never surprise each other. To change something, you ask Discord, and a new object comes back.

You can ask through the object itself. `await role.delete()` deletes a role, and nobody has to pass the REST client along. But how does the role know the client, and the server that it belongs to?

When Phobos reads an answer or an event from Discord, it knows the client, and nearly always the server too. While the JSON becomes objects, it keeps the two in one small object called the *origin*. Every model that is made in this moment takes a reference to it. So a server with 200 roles has one origin and not 200.

The origin is not a field. That has three effects:

- Two roles with the same content are equal, no matter which client brought them.
- The client is not in the text when you print a model, and not in the JSON when you save it.
- A model that you make yourself, or load from a file, has no origin. If you then call `role.delete()`, you get an error. [`models.connect(role, rest, guild_id=guild_id)`][phobos.models.connect] makes a copy that can act. It needs the client and the server, because such a role knows neither of them.

A copy with changes keeps the origin when you make it with [`models.replace(role, name="Pilots")`][phobos.models.replace]. The function `msgspec.structs.replace` does not know about it, so its copy cannot act.

There is no hidden global client. With two bots in one program, each role still knows which bot brought it.

## How Phobos is tested

--8<-- "state.md"

Most tests start a small Discord on your computer: a gateway, a REST API and a voice server. Phobos connects to it as it would to the real one, over WebSockets, HTTP and UDP. The small Discord checks what Phobos sends, cuts lines in the middle, loses packets, and answers with errors. It is made from Discord's documentation. So if we have misunderstood something there, both have the same mistake, and the tests do not notice it.

These commands check the code. The first one installs what they need, and the second one also puts the code into the right form:

```bash
uv sync --all-extras
uv run ruff format .
uv run ruff check .
uv run mypy
uv run pyright
uv run lint-imports
uv run pytest -q
```

mypy and pyright both run in their strict mode, because they find different mistakes. Phobos supports Python 3.12, 3.13 and 3.14.

This site is tested as well. The examples on it are checked for types, and the complete ones run against the small Discord. This command checks the pages and builds the site:

```bash
uv run --all-extras --group docs pytest -q tests/project/test_pages.py tests/project/test_page_code.py tests/project/check_site.py
```

## What goes wrong

The first two texts stand in the log of a bot, and the others are errors.

### `greet failed on MessageCreate`

Your handler `greet` raised an error. Below this line, the log shows the error and the line in your code. All other handlers go on, and the next event starts `greet` again.

### `slow needed more than 5 seconds and was cancelled`

The bot stopped while your handler `slow` was still working. It had 5 seconds to finish. If something must not be cut off in the middle, do it in small steps, and save after each one.

### `AttributeError: immutable type: 'Role'`

You tried to change a model, for example with `role.name = "Captains"`. Models are frozen. Ask Discord for the change, or [make a copy](#how-a-model-knows-its-client).

### `The plugin 'reports' is not loaded any more, so its scope takes nothing new.`

Something in your plugin still runs after the unloading, and wants to start a job or add a handler. It was probably started with `asyncio.create_task`. Start it with `scope.spawn`, and it ends together with the plugin.

### `phobos.gateway is not allowed to import phobos.restful`

You are changing Phobos, and `lint-imports` has found an import that points the wrong way. Describe what the part needs in a small `Protocol`, as [How parts meet](#how-parts-meet) shows.

## Where to go on

- [How Discord works](index.md) follows one command from the phone to your function and back.
- [Security](../guides/security.md) says what Phobos protects, and what you have to do yourself.
- [Types](../guides/typing.md) shows what a type checker can find in your bot.
- [Testing](../guides/testing.md) uses the same ideas for your own commands.

Do you want to change something in Phobos? Read [Help with Phobos](../contributing.md), and open [an issue](https://github.com/artyyykiwi/phobos/issues) first.

--8<-- "help.md"
