# Testing

You can try your bot by hand: start it, open Discord, write a command, look at the answer. After each change, you do it again. A test does the same in milliseconds, without Discord and without a token. This page shows how to test commands, events, buttons and timers.

## The smallest test

Put your commands into a file of their own, so that a test can import them without starting the bot:

```python title="dice.py"
from typing import Annotated

from phobos import commands
from phobos import interactions


@commands.command()
async def add(
    context: interactions.Context,
    a: Annotated[int, commands.integer("The first number", max_value=100)],
    b: Annotated[int, commands.integer("The second one", max_value=100)],
) -> None:
    """Add two numbers."""
    await context.respond(str(a + b))
```

Your bot takes it with `app.add(dice.add)`. The test is in a file beside it. Its name begins with `test_`:

```python title="test_dice.py"
from phobos import testing

import dice


async def test_add() -> None:
    answers = await testing.run(dice.add, a=2, b=3)

    assert answers[0].content == "5"
```

`testing.run` uses the command as a person would, with its own checks and hooks. Those of a [group](#commands-in-a-group) or a [plugin](#plugins) do not run. You get back what the bot would have written. `assert` says what must be true. If it is not, the test fails.

To run tests, you need the packages `pytest` and `pytest-asyncio`:

=== "uv"

    ```bash
    uv add --dev pytest pytest-asyncio
    ```

=== "pip"

    ```bash
    pip install pytest pytest-asyncio
    ```

Write this into your `pyproject.toml`, so that tests can be `async def`. If you have no such file, make one with only these lines:

```toml title="pyproject.toml"
[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
pythonpath = ["."]
```

The second line only keeps `pytest-asyncio` from printing a warning. The third one lets tests in another folder, such as `tests`, find your files.

Now start all tests:

=== "uv"

    ```bash
    uv run pytest
    ```

=== "pip"

    ```bash
    pytest
    ```

```text
test_dice.py .                                                     [100%]

========================== 1 passed in 0.12s ==========================
```

Break something on purpose, for example write `a - b`, and run it again. A test that cannot fail is worth nothing.

## A command that is a class

Give `testing.run` an object, as you do it for `app.add`:

=== "Function"

    ```python
    @commands.command()
    async def double(context: interactions.Context, number: int) -> None:
        """Double a number."""
        await context.respond(str(number * 2))


    async def test_double() -> None:
        answers = await testing.run(double, number=4)

        assert answers[0].content == "8"
    ```

=== "Class"

    ```python
    class Double(commands.Command):
        name = "double"
        description = "Double a number."
        number = commands.integer("The number")

        @override
        async def run(self, context: interactions.Context) -> None:
            await context.respond(str(self.number * 2))


    async def test_double_as_a_class() -> None:
        answers = await testing.run(Double(), number=4)

        assert answers[0].content == "8"
    ```

## What an answer has

`testing.run` returns a list, because a command can answer several times. Each one is a [`testing.Answer`][phobos.testing.Answer]:

- `answer.content` is the text.
- `answer.is_private` says whether only the person can see it.
- `answer.message` is everything: `answer.message.embeds`, `answer.message.components`, `answer.message.files` and so on.

When a check says no, this is an answer too, as it is for a person.

An error in your command comes out of `testing.run`. So your test fails and shows the line. If the error is what you want, say so:

```python
import pytest


@commands.command()
async def divide(context: interactions.Context, a: int, b: int) -> None:
    """Divide two numbers."""
    await context.respond(str(a / b))


async def test_nobody_divides_by_zero() -> None:
    with pytest.raises(ZeroDivisionError):
        await testing.run(divide, a=1, b=0)
```

## Commands in chat

`testing.say` writes a message to a bot that has the prefix `!`. It returns the texts of the answers:

```python
@commands.command()
async def times(context: interactions.Context, a: int, b: int) -> None:
    """Multiply two numbers."""
    await context.respond(str(a * b))


async def test_times_in_chat() -> None:
    assert await testing.say("!times 2 3", times) == ["6"]
    assert await testing.say("times 2 3", times) == []
    assert await testing.say("!times 2", times) == [
        "`b` is missing. Usage: `!times <a> <b>`"
    ]
```

Behind the text, you can give several commands, and also groups. If a channel stands in the message, the test takes it as one that the person can see.

### Commands in a group

A command does not know its group. So `testing.run` uses only the command itself, without the checks and hooks of the group. Give the whole group to `testing.say`, and they run too:

```python
P = permissions.Permissions
admin = commands.Group(
    "admin", "Look after the server", checks=[hooks.Needs(P.MANAGE_GUILD)]
)


@admin.command()
async def rename(context: interactions.Context, name: str) -> None:
    """Give the server another name."""
    await context.respond(f"We are {name} now.")


async def test_only_managers_rename() -> None:
    answers = await testing.run(rename, name="Mars")
    refused = await testing.say("!admin rename Mars", admin)

    assert answers[0].content == "We are Mars now."
    assert refused == ["You need these permissions: Manage Guild."]
```

## Commands after a right click

They have no options, so `testing.run` cannot use them. Call `run` yourself, with a context and with what somebody has clicked on. The answers are in the context then:

```python
@commands.user_command("Wave")
async def wave(context: interactions.Context, user: models.User) -> None:
    await context.respond(f"{context.user.mention} waves at {user.mention}.")


async def test_wave() -> None:
    context = testing.FakeContext()
    ben = models.User(id=models.Snowflake(5), username="ben")

    await wave.run(context, ben)

    assert context.answers[0].content.endswith("waves at <@5>.")
```

## Who uses the command

Without anything else, the person is somebody without special permissions, in a server. For another person, make a [`testing.FakeContext`][phobos.testing.FakeContext]:

```python
@commands.command(checks=[hooks.Needs(permissions.Permissions.BAN_MEMBERS)])
async def warn(context: interactions.Context, member: models.Member) -> None:
    """Warn somebody."""
    await context.respond(f"Be careful, {member.mention}.")


async def test_only_moderators_warn() -> None:
    ben = models.Member(
        user=models.User(id=models.Snowflake(5), username="ben")
    )
    moderator = testing.FakeContext(
        allowed=permissions.Permissions.BAN_MEMBERS
    )

    allowed = await testing.run(warn, moderator, member=ben)
    refused = await testing.run(warn, member=ben)

    assert allowed[0].content == "Be careful, <@5>."
    assert "Ban Members" in refused[0].content
```

| Setting | Who or where |
| --- | --- |
| `allowed=` | what the person may do in this channel |
| `user=` | a certain `models.User`. Without it, each context is somebody new. |
| `guild_id=None` | a direct message |
| `channel_id=` | a certain channel |
| `shared=` | [what the bot shares](#shared-values), such as a database |

One context is one person. For a [cooldown](permissions-and-checks.md), use the same one twice:

```python
@commands.command(checks=[hooks.Cooldown(1, seconds=60)])
async def daily(context: interactions.Context) -> None:
    """Get your daily coins."""
    await context.respond("Here are 100 coins.")


async def test_only_once_a_minute() -> None:
    ada = testing.FakeContext()

    await testing.run(daily, ada)
    second = await testing.run(daily, ada)

    assert "Try again" in second[0].content
```

## What a command does in Discord

Many commands do more than answer. They give roles, ban people or write into channels. In a test, nothing of this happens. Instead, `context.rest.calls` has a list of what the command wanted:

```python
@commands.command()
async def kick(context: interactions.Context, member: models.Member) -> None:
    """Throw somebody out."""
    await member.kick(reason="Too loud")
    await context.respond("Done.")


async def test_kick() -> None:
    context = testing.FakeContext()
    ben = models.Member(
        user=models.User(id=models.Snowflake(5), username="ben")
    )

    await testing.run(kick, context, member=ben)

    assert context.rest.calls == [
        testing.Call(
            name="remove_guild_member",
            arguments=(context.guild_id, 5),
            options={"reason": "Too loud"},
        )
    ]
```

The name is the one of the method in [`restful.RESTClient`][phobos.restful.RESTClient]. If you do not know it, write `print(context.rest.calls)` into the test and look. A message that is [too long or empty](layouts.md#phobos-counts-for-you) is not in the list. It raises an error, as it does in the real bot.

### When the command needs an answer from Discord

Some methods return something, such as `guild.create_role`. The test says what Discord answers, under the name of the call:

```python
@commands.command()
async def team(context: interactions.Context, name: str) -> None:
    """Make a role for a team."""
    guild = await context.fetch_guild()
    try:
        role = await guild.create_role(name=name)
    except errors.ForbiddenError:
        await context.respond("I may not make roles here.")
        return
    await context.respond(f"Here is {role.mention}.")


async def test_team() -> None:
    context = testing.FakeContext()
    context.rest.answers["create_guild_role"] = models.Role(
        id=models.Snowflake(7), name="Red"
    )

    answers = await testing.run(team, context, name="Red")

    assert answers[0].content == "Here is <@&7>."
```

The answer can also be an error. This is the only comfortable way to test what your bot does when it lacks a permission:

```python
async def test_team_without_the_permission() -> None:
    context = testing.FakeContext()
    context.rest.answers["create_guild_role"] = errors.ForbiddenError(
        "POST /guilds/2/roles",
        status=403,
        code=50013,
        text="Missing Permissions",
    )

    answers = await testing.run(team, context, name="Red")

    assert answers[0].content == "I may not make roles here."
```

For a call that returns several objects, such as `guild.fetch_roles()`, the answer is a list.

This works for the methods of objects: `member.kick()`, `channel.send()`, `context.user.send()`. If your code calls `app.rest` directly, that goes to the real Discord. In a file that you want to test, use the methods of objects. If you have an object of your own, `context.rest.connect(guild)` gives you a copy whose methods end up in `calls` too.

## Shared values

Commands can ask for a database or for [settings](settings.md). Give them to the context:

```python
class Coins:
    """Remembers how many coins people have."""

    def __init__(self) -> None:
        self.of: dict[int, int] = {}


@commands.command()
async def balance(
    context: interactions.Context, coins: shared.Shared[Coins]
) -> None:
    """See your coins."""
    await context.respond(f"{coins.of.get(context.user.id, 0)} coins")


async def test_balance() -> None:
    coins = Coins()
    context = testing.FakeContext(shared={Coins: coins})
    coins.of[context.user.id] = 50

    answers = await testing.run(balance, context)

    assert answers[0].content == "50 coins"
```

Use a new object for every test. With SQLite, `sqlite3.connect(":memory:")` is a database that exists only for this one test.

## Buttons and forms

A button has a method `click`. Give it a context and the state:

```python
class Order(models.Model, frozen=True, kw_only=True):
    coins: int


@components.button("pay", "Pay", Order)
async def pay(context: interactions.Context, state: Order) -> None:
    await context.respond(f"You have paid {state.coins} coins.")


async def test_pay() -> None:
    context = testing.FakeContext()

    await pay.click(context, Order(coins=5))

    assert context.answers[0].content == "You have paid 5 coins."
```

`context.answers` is the same list that `testing.run` returns. A menu has `pick(context, state, values)` instead. `click`, `pick` and the `submit` of a form run only your function, without its `checks`. So test a check alone, or with a command. `click` also does not know the [shared values](#shared-values) of the context: a button that asks for one ends in a `NotSharedError`. Put its work into a function that a test can call.

For a form, test two things. First, that the command opens it. `context.form` has the form then:

```python
class Report(components.Form[components.Empty]):
    name = "report"
    title = "Report a problem"
    state_type = components.Empty
    text = components.TextField("What happened?")

    @override
    async def submit(
        self, context: interactions.Context, state: components.Empty
    ) -> None:
        await thank(context, self.text)


async def thank(context: interactions.Context, text: str) -> None:
    await context.respond(f"Thank you. You wrote {len(text)} letters.")


@commands.command()
async def report(context: interactions.Context) -> None:
    """Tell us what does not work."""
    await context.open_form(Report.build(components.Empty()))


async def test_report_opens_a_form() -> None:
    context = testing.FakeContext()

    await testing.run(report, context)

    assert context.form is not None
    assert context.form.title == "Report a problem"
```

Second, what happens with the text. Put this into a function of its own, such as `thank`. Then the test does not need the form:

```python
async def test_the_answer_to_a_report() -> None:
    context = testing.FakeContext()

    await thank(context, "It is broken")

    assert context.answers[0].content == "Thank you. You wrote 12 letters."
```

## Events

A handler is still a normal function. `testing.message` makes an event for it, as if somebody had written a message:

```python
async def be_polite(event: events.MessageCreate) -> None:
    if event.content == "hello":
        await event.respond("Hello!")


async def test_be_polite() -> None:
    context = testing.FakeContext()

    await be_polite(testing.message("hello", context))

    assert [call.name for call in context.rest.calls] == ["send"]
```

For other events, make the object yourself, such as `events.GuildMemberAdd(...)`, and connect it with `context.rest.connect(event)`.

If you want to test that the right handler gets the event, use a dispatcher. `finish` waits until all handlers are done:

```python
async def test_only_messages_count() -> None:
    seen: list[str] = []
    dispatcher = listeners.Dispatcher()

    @dispatcher.listen()
    async def count(event: events.MessageCreate) -> None:
        seen.append(event.content)

    dispatcher.dispatch(testing.message("one"))
    dispatcher.dispatch(testing.message("two"))
    await dispatcher.finish()

    assert seen == ["one", "two"]
```

An error in a handler does not come out of `finish`, because it only goes to the log. So call the handler itself when you test what it does.

## Plugins

A [plugin](plugins.md) that is made with decorators needs nothing special: `testing.run(dice.roll, sides=6)` works. In a class, take the command out of `provide_commands`, and call the handlers like any other method:

```python
class Activity(plugins.Plugin):
    name = "activity"

    def __init__(self) -> None:
        super().__init__()
        self.counts = collections.Counter[int]()

    @override
    def provide_commands(self) -> Sequence[commands.AnyCommand]:
        return [commands.command()(self.show)]

    @listeners.listen()
    async def count(self, event: events.MessageCreate) -> None:
        self.counts[event.author.id] += 1

    async def show(self, context: interactions.Context) -> None:
        """See how much you have written."""
        await context.respond(f"{self.counts[context.user.id]} messages.")


async def test_activity() -> None:
    plugin = Activity()
    ada = testing.FakeContext()

    await plugin.count(testing.message("hello", ada))
    (show,) = plugin.provide_commands()
    assert isinstance(show, commands.Command)
    answers = await testing.run(show, ada)

    assert answers[0].content == "1 messages."
```

The `checks` of the plugin itself do not run here. To see whether the whole plugin loads, give it to a [`plugins.PluginManager`](plugins.md#without-a-bot).

## Timers

Do not wait for a timer in a test. Its function has no parameters, so just call it:

```python
reminders = ["Drink some water."]


@tasks.every(datetime.timedelta(hours=1))
async def send_next() -> None:
    if reminders:
        print(reminders.pop())


async def test_send_next() -> None:
    await send_next()

    assert reminders == []
```

If you have written a [schedule of your own](timers.md#a-rule-of-your-own), call its `next_after` with some moments. That needs no waiting either:

```python
def test_every_starts_after_one_interval() -> None:
    noon = datetime.datetime(2027, 1, 1, 12, tzinfo=datetime.UTC)
    schedule = tasks.Every(datetime.timedelta(minutes=10))

    moment = schedule.next_after(noon, last=noon)

    assert moment == noon + datetime.timedelta(minutes=10)
```

## What a test cannot tell you

A test of this kind knows nothing about your server. These things show up only in Discord:

- whether the bot has the permissions and the [intents](intents.md) that it needs
- how a message looks
- whether Discord accepts everything. Phobos checks the limits that it knows, such as the length of a text, but it does not know all of them.

So have a small server of your own, and try new things there. Other people should not notice your tests.

## What goes wrong

### `async def functions are not natively supported.`

The package `pytest-asyncio` is missing, or pytest does not see `asyncio_mode = "auto"`. Is `pyproject.toml` in the folder in which you start pytest?

### `ModuleNotFoundError: No module named 'dice'`

Pytest looks only in the folder of the test. If your tests are somewhere else, add `pythonpath = ["."]`, as [above](#the-smallest-test).

### `KeyError: 'DISCORD_TOKEN'`

The test imports the file that makes the bot, and there is no token. Put the commands into another file, as [above](#the-smallest-test). The test does not need a token.

### The test never ends

It imports a file that calls `app.run()`. Put this line below `if __name__ == "__main__":`. Then it runs only if you start the file yourself.

### `BadValueError: add needs 'b'.`

A person must enter this option, so the test has to do it too. The same error comes for a name that the command does not have, and for a number that is too large.

### `ValueError: get_guild_roles asks Discord for something, and the test gives no answer.`

The command wants to know something from Discord. Write the answer into the test, as [above](#when-the-command-needs-an-answer-from-discord). The end of the error shows the line.

### `AttributeError: 'NoneType' object has no attribute 'name'`

A method such as `guild.create_role` has returned `None`, because the test gives no answer for it. Look at the last lines of the error. There, Phobos says which call it was.

### `NotSharedError: /balance wants 'coins', but no Coins was shared.`

Give the value to the context: `testing.FakeContext(shared={Coins: Coins()})`.

--8<-- "help.md"

## Next

- [Errors and logging](errors-and-logging.md): what people and you see when something goes wrong
- [Plugins](plugins.md): small files are easier to test
- [Settings](settings.md): one bot for testing and one for real
