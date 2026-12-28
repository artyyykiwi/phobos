# Errors and logging

Something will go wrong in your bot one day. Somebody enters a zero, a database is offline, a channel is gone. This guide shows who hears about it: the person, your own code and the log.

## You get a lot for free

This command fails if somebody enters 0:

```python
@app.command()
async def share(context: bot.Context, people: int) -> None:
    """Share 100 cookies."""
    await context.respond(f"Everybody gets {100 // people}.")
```

The bot does not stop. The person reads "Something went wrong.", and nobody else sees it. The log tells you which command failed, on which line, and why:

```text
2026-12-27 12:40:11 ERROR   phobos.interactions /share failed
    Traceback (most recent call last):
      ...
      File "bot.py", line 14, in share
        await context.respond(f"Everybody gets {100 // people}.")
    ZeroDivisionError: division by zero
```

Read such a block from below. The last line says what happened, and the lines above it say where. Most of them are from inside Phobos, here they are left out as dots. Look for the name of your own file.

The person never sees these details, because they can hold something private.

There is one exception, because a moderator can do something about it. If Discord refuses the bot because it lacks a permission, the person reads "I am not allowed to do this. I need a permission or a higher role." The log has [the rest](../troubleshooting.md#the-bot-lacks-a-permission). To say it before anything happens, use [`hooks.BotNeeds`](permissions-and-checks.md#what-the-bot-may-do).

## Say no

Often nothing is broken, and you only want to say no. For a permission, the setting [`needs`](permissions-and-checks.md#ask-for-a-permission) does it for you. For all else, raise [`errors.CheckFailedError`][phobos.errors.CheckFailedError] with a sentence for the person:

```python
jar = ["cookie"] * 100


@app.command()
async def cookies(context: bot.Context, number: int) -> None:
    """Take some cookies."""
    if number < 1:
        raise errors.BadValueError("Take at least one.")
    if number > len(jar):
        raise errors.CheckFailedError("There are not so many left.")
    del jar[:number]
    await context.respond("Enjoy!")
```

[`errors.BadValueError`][phobos.errors.BadValueError] is for something wrong that the person has entered. Both stop the command, and only the person who used it reads the text. They are an answer and not a failure, so the log stays empty. This works in every function that the command calls, as deep as you like.

## Handle an error yourself

For an error that you expect, `try` and `except` in the command is the best way:

```python
@app.command()
async def greet(context: bot.Context, person: models.Member) -> None:
    """Send somebody a message."""
    try:
        await person.send("Hello!")
    except errors.ForbiddenError:
        await context.respond("They take no messages.", private=True)
        return
    await context.respond("Done.", private=True)
```

A handler for errors gets everything that you did not catch. It gets the context, so it can answer, and the error:

=== "Function"

    ```python
    @app.command()
    async def price(context: bot.Context, fruit: str) -> None:
        """Look up a price."""
        prices = {"apple": 3, "pear": 4}
        await context.respond(f"{prices[fruit]} coins.")


    @price.handles_errors
    async def explain(context: bot.Context, error: Exception) -> None:
        if not isinstance(error, KeyError):
            raise error
        await context.respond("I do not sell this.", private=True)
    ```

=== "Class"

    ```python
    class Price(commands.Command):
        name = "price"
        description = "Look up a price"
        fruit = commands.string("What do you want?")

        @override
        async def run(self, context: bot.Context) -> None:
            prices = {"apple": 3, "pear": 4}
            await context.respond(f"{prices[self.fruit]} coins.")

        @override
        async def on_error(self, context: bot.Context, error: Exception) -> None:
            if not isinstance(error, KeyError):
                raise error
            await context.respond("I do not sell this.", private=True)


    app.add(Price())
    ```

`raise error` is important. It means "this one is not for me", and the next one gets it. If you leave it out, the error is gone and nobody ever hears of it.

Buttons, menus and forms can have such a handler too, with `hello.handles_errors` for a button `hello`, or with `on_error` in the class.

The next one is the handler of the whole bot. It gets what is left from commands, buttons, menus and forms:

```python
@app.handles_errors
async def apologize(context: bot.Context, error: Exception) -> None:
    if isinstance(error, TimeoutError):
        await context.respond("That took too long. Try it again.")
        return
    raise error
```

So an error goes from one to the next, until somebody takes it. The way starts at the top:

<figure class="diagram">
--8<-- "docs/assets/diagrams/error-way.svg"
</figure>

If a handler takes an error but does not answer, the person reads the same as without a handler. A handler can also ask for [shared values](shared-values.md), for example to write the error into a database.

### Without a person

Nobody waits for an answer after an event, in a timer or in a job of `app.spawn`. So there is no handler for errors, and they go to the log. Everything else goes on, and a timer runs again the next time:

```text
2026-12-27 12:41:30 ERROR   phobos.listeners welcome failed on GuildMemberAdd
2026-12-27 12:45:00 ERROR   phobos.tasks     The timer remind failed
```

## Mistakes before the start

Phobos looks at your whole program before it connects. It then names everything that is wrong, and not only the first thing:

```text
phobos.errors.StartError: The bot did not start.
- greet would never hear GuildMemberAdd. Write intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS, and turn it on in Discord's developer portal.
- /coins wants 'database', but no Database was shared. Call share(Database, ...) first.
```

Each line says how to fix it. Some mistakes show up even earlier, on the line where they stand, such as a command with a name that Discord does not allow. In a test, [`await app.check()`](testing.md#the-whole-bot) finds the same mistakes, and never connects.

## Which errors are there?

Everything that Phobos raises on purpose is a [`errors.PhobosError`][phobos.errors.PhobosError]. Only for a wrong argument, it can also be a normal `ValueError`. [The reference](../reference/errors.md) has them all. These are the ones that you may want to catch:

| Error | When |
| --- | --- |
| [`errors.ForbiddenError`][phobos.errors.ForbiddenError] | The bot has no permission, or a person takes no messages. |
| [`errors.NotFoundError`][phobos.errors.NotFoundError] | The channel, message or person is gone. |
| [`errors.HTTPError`][phobos.errors.HTTPError] | Discord refuses a call for any reason. The two above belong to it. |
| [`errors.UnreachableError`][phobos.errors.UnreachableError] | There is no connection to Discord. |
| [`errors.InvalidMessageError`][phobos.errors.InvalidMessageError] | A message is too long or empty. Its `problems` name everything. |
| [`errors.NotCachedError`][phobos.errors.NotCachedError] | The bot has no [cache](cache.md), or the cache was not told to keep this. |

Do not catch `Exception` everywhere to keep the bot running. It runs anyway, and you would only hide your own mistakes.

## The log

`app.run()` shows a small moon and then the log. Each line has a time, a level, the part that writes it, and what happened:

```text
2026-12-27 12:31:05 INFO    phobos.gateway   Connecting to Discord
```

The level says how important it is. `INFO` is normal life, `WARNING` is something that you should look at, and `ERROR` means that something did not work.

### Say more or less

```python title="bot.py"
from phobos import bot

app = bot.Bot(logs="DEBUG", banner=False)


@app.command()
async def ping(context: bot.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


app.run()
```

`logs="DEBUG"` shows every event and every call, and how long it took. This is the first thing to try when you do not know what your bot is doing. `logs="WARNING"` shows only problems. `banner=False` leaves out the moon. With `logs=None`, Phobos does not touch the log at all.

One part alone can say more than the others. Every part has its own name, which stands in the lines:

```python
logging.getLogger("phobos.restful").setLevel("DEBUG")
```

### Write into it yourself

The log is the normal `logging` of Python. So your own lines stand between those of Phobos:

```python
_log = logging.getLogger(__name__)


@app.command()
async def feed(context: bot.Context, amount: int) -> None:
    """Feed the cat."""
    _log.info("The cat got %d fish", amount)
    await context.respond("Meow.")
```

If you catch an error and want its lines in the log too, call `_log.exception("The cat ran away")` inside of `except`.

### Into a file

Call [`logs.setup`][phobos.logs.setup] first, and then add a handler of your own. `app.run()` sees that there is a log already, and changes nothing:

```python title="bot.py"
import logging
from logging import handlers

from phobos import bot
from phobos import logs

logs.setup()
file = handlers.RotatingFileHandler(
    "bot.log", maxBytes=5_000_000, backupCount=3, encoding="utf-8"
)
file.setFormatter(logs.Formatter())
logging.getLogger().addHandler(file)

app = bot.Bot()


@app.command()
async def ping(context: bot.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


app.run()
```

The log now goes to the terminal and into `bot.log`. When the file has 5 MB, a new one begins, and the three newest old ones stay. [`logs.Formatter`][phobos.logs.Formatter] writes lines without colors, unless you say `color=True`. The level now belongs into `logs.setup("DEBUG")`, because the bot does not look at its own any more.

### Without `app.run()`

`logs.setup()` also works alone. Call it at the start of every program that uses only a part of Phobos, or that starts its bot with `await app.start()`. Without it, Python shows only warnings and errors, and without the time.

Phobos uses colors if your terminal can show them. The variable `NO_COLOR` turns them off, and `FORCE_COLOR` turns them on.

### What never stands in the log

Phobos does not write your token, the text of messages, or what people enter. So you can show a log to somebody who helps you. But your own code can break this. If you raise `ValueError(f"wrong password {text}")`, the password stands in the log.

## What goes wrong

### The log is empty

- Do you start the bot with `await app.start()`? Then call `logs.setup()` before it.
- Has another library set up `logging` first? Then Phobos changes nothing. Set the level yourself with `logging.getLogger().setLevel("INFO")`.

### `'LOUD' is no level for the log. Write DEBUG, INFO, WARNING, ERROR or CRITICAL.`

The level has a typing mistake.

### `/price ended without an answer, so Phobos sent 'Done.'`

Your command has no `context.respond` on this way through the code. Look at every `if` and `return`.

### The person reads "Something went wrong.", but the log is empty

A handler for errors has taken the error and gave no answer. It needs `raise error` at its end, for everything that it does not know.

### My handler does not get the error

It gets no `CheckFailedError` and no `BadValueError`, because the person reads those directly. And it gets no errors from events and timers.

--8<-- "help.md"

## Next

- [Permissions and checks](permissions-and-checks.md): say no before the command starts
- [Testing](testing.md): find mistakes before other people do
- [Inside Phobos](../how-it-works/phobos-inside.md#where-errors-go): where every kind of error goes
