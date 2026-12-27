# Shared values

Many functions need the same thing: a database, a web session, or the settings of your bot. Share it once with the bot. After that, every function can ask for it with a parameter.

## The smallest example

=== "Function"

    ```python title="bot.py"
    import collections
    import os

    from phobos import bot
    from phobos import interactions
    from phobos import shared


    class Bank:
        def __init__(self) -> None:
            self.coins = collections.Counter[int]()


    app = bot.Bot(os.environ["DISCORD_TOKEN"])
    app.share(Bank, Bank())


    @app.command()
    async def work(
        context: interactions.Context, bank: shared.Shared[Bank]
    ) -> None:
        """Earn a coin."""
        bank.coins[context.user.id] += 1
        await context.respond(f"You have {bank.coins[context.user.id]}.")


    app.run()
    ```

    `app.share(Bank, Bank())` says: whoever asks for a `Bank` gets this one. The parameter `bank` asks for it.

=== "Class"

    ```python title="bot.py"
    import collections
    import os
    from typing import override

    from phobos import bot
    from phobos import commands
    from phobos import interactions


    class Bank:
        def __init__(self) -> None:
            self.coins = collections.Counter[int]()


    class Work(commands.Command):
        name = "work"
        description = "Earn a coin"

        def __init__(self, bank: Bank) -> None:
            self.bank = bank

        @override
        async def run(self, context: interactions.Context) -> None:
            self.bank.coins[context.user.id] += 1
            coins = self.bank.coins[context.user.id]
            await context.respond(f"You have {coins}.")


    app = bot.Bot(os.environ["DISCORD_TOKEN"])
    app.add(Work(Bank()))

    app.run()
    ```

    A class needs nothing special. It gets its things in `__init__`, as in any other Python program.

Discord never sees the parameter. `/work` has no options, because `shared.Shared[...]` belongs to you and not to the person.

Phobos looks only at the type in the brackets. The name of the parameter and its place are free, as long as the context or the event stays first. In a button, the state stays second.

## Why not a global variable?

For a small bot in one file, a global variable is fine. Shared values help you when the bot grows:

- [Plugins](plugins.md) are in other files. They get the value without an import of your `bot.py`.
- A test can give another value to the same function, such as an empty database.
- If you forget to share something, the bot says so before it connects.
- A value can be [new for each call](#something-new-for-each-call).

## Who can ask

| Function | Can it ask? |
| --- | --- |
| Commands, and their functions for suggestions | yes |
| Right clicks | yes |
| Buttons, menus and forms | yes |
| Functions for events | yes |
| Functions for errors, `handles_errors` | yes |
| Checks and hooks | no. Make them with a function that has the value already |
| Timers | no. Use the object itself, or a class |
| Methods for commands in a class | no. Take the value in `__init__` |

This is how it looks for an event and a button:

```python
class Bank:
    def __init__(self) -> None:
        self.coins = collections.Counter[int]()


bank = Bank()
app.share(Bank, bank)


@app.listen()
async def reward(
    event: events.MessageCreate, bank: shared.Shared[Bank]
) -> None:
    if not event.author.bot:
        bank.coins[event.author.id] += 1


@app.button("rob", "Rob the bank", components.Empty)
async def rob(
    context: interactions.Context,
    state: components.Empty,
    bank: shared.Shared[Bank],
) -> None:
    bank.coins.clear()
    await context.respond("The bank is empty now.")


@app.every(datetime.timedelta(hours=1))
async def pay_interest() -> None:
    for user_id in bank.coins:
        bank.coins[user_id] += 1
```

The last one is a timer. It uses the variable `bank` from above.

## Open something first, and close it at the end

A database has to be open before the first command, and closed after the last one. `app.run()` returns when the bot has ended, so a `with` around it does both:

```python title="bot.py"
import contextlib
import os
import sqlite3

from phobos import bot
from phobos import interactions
from phobos import shared

app = bot.Bot(os.environ["DISCORD_TOKEN"])


@app.command()
async def note(
    context: interactions.Context,
    text: str,
    database: shared.Shared[sqlite3.Connection],
) -> None:
    """Write something down."""
    with database:  # This saves the change.
        database.execute(
            "INSERT INTO notes VALUES (?, ?)", (context.user.id, text)
        )
    await context.respond("I will remember that.", private=True)


with contextlib.closing(sqlite3.connect("notes.db")) as database:
    database.execute("CREATE TABLE IF NOT EXISTS notes (user, text)")
    app.share(sqlite3.Connection, database)
    app.run()
```

SQLite is a part of Python, and it is fast enough for a small bot. While it works, the whole bot waits, so use an `async` library for a big database. Such a library needs `await` to connect. Then share it in [`prepare`](bot.md#do-something-before-it-connects):

```python
class Database:
    async def connect(self) -> None:
        print("Connected.")


async def prepare() -> None:
    database = Database()
    await database.connect()
    app.share(Database, database)


app.run(prepare)
```

If the library has an `async with`, put it [around `app.start()`](bot.md#run-it-inside-a-program-of-your-own).

## Something new for each call

`app.share` gives the same object to everyone. Sometimes each call should have its own, for example a connection that saves at the end, or undoes everything if the command fails. Write a function that opens it, with a `yield` in the middle:

```python
from collections.abc import AsyncGenerator


class Savings:
    def __init__(self, database: sqlite3.Connection) -> None:
        self.database = database
        database.execute("CREATE TABLE IF NOT EXISTS savings (user, coins)")

    def change(self, user_id: int, coins: int) -> None:
        self.database.execute(
            "INSERT INTO savings VALUES (?, ?)", (user_id, coins)
        )


@contextlib.asynccontextmanager
async def open_savings() -> AsyncGenerator[Savings]:
    with contextlib.closing(sqlite3.connect("savings.db")) as database:
        with database:  # Saves at the end, or undoes all after an error.
            yield Savings(database)


app.commands.shared.put_opener(Savings, open_savings)


@app.command()
async def give(
    context: interactions.Context,
    who: commands.UserId,
    coins: Annotated[int, commands.integer("How many", min_value=1)],
    savings: shared.Shared[Savings],
) -> None:
    """Give somebody your coins."""
    savings.change(context.user.id, -coins)
    savings.change(who, coins)
    await context.respond("They have it.")
```

If something fails between the two changes, nobody loses coins.

- `put_opener` takes the function itself. Do not call it: `open_savings`, and not `open_savings()`.
- `app.commands.shared`, `app.components.shared` and `app.dispatcher.shared` are one and the same. It counts for commands, buttons and events together.
- Phobos opens the value before your function starts, and closes it when the function is done. An error arrives at the `yield`, so a `with` there notices it.
- If a function has two parameters with the same type, both get the same value.
- Opening takes a moment. So two events can reach your function in another order than they came.

## Good to know

**The type must be exactly the same.** If you share a `SmallBank`, nobody gets it who asks for a `Bank`. But you can share it under the other name: `app.share(Bank, SmallBank())`.

**One type, one value.** For two databases, make two classes. A second `app.share` with the same type replaces the first one. Calls that run already keep the old value.

**Simple types are a bad idea.** `shared.Shared[str]` works, but nobody knows which text it is. Put your settings into a class of their own. [Settings](settings.md) shows how.

**Type checkers understand it.** For them, `shared.Shared[Bank]` is the same as `Bank`. Your editor shows what the object can do.

## Without a bot

The parts of Phobos work alone, and shared values do too. Make one [`shared.Values`][phobos.shared.Values], and give it to each part:

```python
values = shared.Values()
values.put(Bank, Bank())

registry = commands.CommandRegistry(rest, shared=values)
dispatcher = listeners.Dispatcher(shared=values)
```

## Test it

A test gives the value to the [`testing.FakeContext`][phobos.testing.FakeContext]:

```python
@app.command()
async def balance(
    context: interactions.Context, bank: shared.Shared[Bank]
) -> None:
    """See how much you have."""
    await context.respond(f"{bank.coins[context.user.id]} coins.")


async def test_a_new_person_has_nothing() -> None:
    context = testing.FakeContext(shared={Bank: Bank()})

    answers = await testing.run(balance, context)

    assert answers[0].content == "0 coins."
```

Each test makes a new bank, so no test can break another.

## What goes wrong

### `/work wants 'bank', but no Bank was shared. Call share(Bank, ...) first.`

The command asks for a `Bank`, and the bot has none. Write `app.share(Bank, ...)` above `app.run()`, or in `prepare`. If you have shared one, look at the type: it must be the same class, and not one that builds on it.

In a test, the text is longer: `In a test, that is testing.FakeContext(shared={...}).`

### `work: nothing fills 'bank'. Write bank: shared.Shared[...], or give it a default.`

A function for an event has a parameter without `shared.Shared`. Phobos cannot guess where the value should come from.

### `work: 'bank' cannot have the type Bank.`

In a command, a parameter without `shared.Shared` is an option for the person. Write `bank: shared.Shared[Bank]`. The end of the error says this too.

### `work: 'bank' must be shared.Shared[...] around one class, without None.`

`shared.Shared[Bank | None]` does not work, because Phobos always gives you a value. Leave out the `None`.

### `work: 'bank' cannot have a default, because Phobos always fills it in. Remove it.`

Take away the `= ...` behind the parameter.

### `open_savings: it opens nothing. Write it with async def and one yield, and put @contextlib.asynccontextmanager above it.`

The function is no opener yet. One of the three things in the text is missing.

### `open_savings: it asks for 'path', but Phobos passes in nothing. Remove that, or give it a default.`

An opener cannot have parameters. Use a variable from outside, or <code>functools.partial</code>.

### `kick: owner_only cannot be a check, because it asks for 'database', but Phobos passes in only context.`

Checks cannot ask for shared values. Write a function that gets the value and returns the check. [Permissions and checks](permissions-and-checks.md#a-check-of-your-own) has an example.

--8<-- "help.md"

## Next

- [Settings](settings.md) reads a file into a class that you can share.
- [Plugins](plugins.md) brings its functions into files of their own.
- [Testing](testing.md) shows more about `FakeContext`.
