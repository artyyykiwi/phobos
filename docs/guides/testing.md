# Testing

You can try your bot by hand: start it, open Discord, write a command, look at the answer. After each change, you do it again. A test does the same in milliseconds, without Discord and without a token. This page shows how to test commands, events, buttons and timers.

## The smallest test

Put your commands into a file of their own, so that a test can import them without starting the bot:

```python title="dice.py"
from phobos import bot
from phobos import commands


@commands.command()
async def add(context: bot.Context, a: int, b: int) -> None:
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

`testing.run` uses the command as a person would, with its own checks and hooks. You get back what the bot would have written. `assert` says what must be true. If it is not, the test fails. A command that is a class goes in as an object, as in `testing.run(Add(), a=2, b=3)`.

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

## What an answer has

`testing.run` returns a list, because a command can answer several times. Each one is a [`testing.Answer`][phobos.testing.Answer]:

- `answer.content` is the text.
- `answer.is_private` says whether only the person can see it.
- `answer.is_deleted` says whether the command has deleted it again.
- `answer.message` is everything: `answer.message.embeds`, `answer.message.components`, `answer.message.files` and so on.

If the command changes an answer, you see how it looks at the end. When a check says no, this is an answer too, as it is for a person.

An error in your command comes out of `testing.run`. So your test fails and shows the line. If the error is what you want, say so:

```python
import pytest


@commands.command()
async def divide(context: bot.Context, a: int, b: int) -> None:
    """Divide two numbers."""
    await context.respond(str(a / b))


async def test_nobody_divides_by_zero() -> None:
    with pytest.raises(ZeroDivisionError):
        await testing.run(divide, a=1, b=0)
```

## Who uses the command

Without anything else, the person is somebody without special permissions, in a server. For another person, make a [`testing.FakeContext`][phobos.testing.FakeContext]:

```python
P = permissions.Permissions
ben = models.Member(user=models.User(id=models.Snowflake(5), username="ben"))


@commands.command(needs=P.BAN_MEMBERS, checks=[hooks.BotNeeds(P.BAN_MEMBERS)])
async def ban(context: bot.Context, who: models.Member) -> None:
    """Ban a member."""
    await context.check_rank(who)
    await who.ban(reason="Too loud")
    await context.respond(f"{who.display_name} is banned.")


async def test_only_moderators_ban() -> None:
    boss = models.Role(id=models.Snowflake(7), position=3)
    moderator = testing.FakeContext(allowed=P.BAN_MEMBERS, roles=[boss])

    allowed = await testing.run(ban, moderator, who=ben)
    refused = await testing.run(ban, who=ben)

    assert allowed[0].content == "ben is banned."
    assert refused[0].content == "You need these permissions: Ban Members."


async def test_the_bot_says_what_it_needs() -> None:
    weak = testing.FakeContext(allowed=P.BAN_MEMBERS, bot_allowed=P(0))

    answers = await testing.run(ban, weak, who=ben)

    assert answers[0].content == "I need these permissions: Ban Members."
```

Without `roles=[boss]`, the moderator would stand no higher than Ben, and `check_rank` would refuse them.

| Setting | Who or where |
| --- | --- |
| `allowed=` | what the person may do in this channel |
| `bot_allowed=` | what the bot itself may do there. Without it, the bot may do everything. |
| `roles=` | the roles of the person, as `models.Role` objects |
| `guild=` | a certain `models.Guild`, for example with more roles than the person has |
| `user=` | a certain `models.User`. Without it, each context is somebody new. |
| `guild_id=None` | a direct message |
| `channel_id=`, `channel=` | a certain channel. The second one takes a `models.Channel`. |
| `message=` | the message with the button, as after a click |
| `locale=` | the language of the person |
| `shared=` | [what the bot shares](#shared-values), such as a database |

One context is one person. For a [cooldown](permissions-and-checks.md#not-too-often), use the same one twice:

```python
@commands.command(checks=[hooks.Cooldown(1, seconds=60)])
async def daily(context: bot.Context) -> None:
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
async def test_the_ban_has_a_reason() -> None:
    boss = models.Role(id=models.Snowflake(7), position=3)
    moderator = testing.FakeContext(allowed=P.BAN_MEMBERS, roles=[boss])

    await testing.run(ban, moderator, who=ben)

    call = moderator.rest.calls[-1]
    assert call.name == "create_guild_ban"
    assert call.arguments == (moderator.guild_id, ben.id)
    assert call.options["reason"] == "Too loud"
```

The name is the one of the method in [`restful.RESTClient`][phobos.restful.RESTClient]. If you do not know it, write `print(context.rest.calls)` into the test and look. A message that is [too long or empty](layouts.md#phobos-counts-for-you) is not in the list. It raises an error, as it does in the real bot.

### When the command needs an answer from Discord

Some methods return something, such as `guild.create_role`. The test says what Discord answers, under the name of the call:

```python
@commands.command()
async def team(context: bot.Context, name: str) -> None:
    """Make a role for a team."""
    guild = await context.fetch_guild()
    try:
        role = await guild.create_role(name=name)
    except errors.ForbiddenError:
        await context.respond("I may not make roles here.")
        return
    await context.respond(f"Here is {role}.")


async def test_team() -> None:
    context = testing.FakeContext()
    context.rest.answers["create_guild_role"] = models.Role(
        id=models.Snowflake(7), name="Red"
    )

    answers = await testing.run(team, context, name="Red")

    assert answers[0].content == "Here is <@&7>."
```

The answer can also be an error, to see what your bot does when Discord says no:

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

### Files

A file that somebody uploads is such an answer too. Its name is `download`:

```python
@commands.command()
async def lines(context: bot.Context, file: models.Attachment) -> None:
    """Count the lines of a text file."""
    content = await file.read(most=1_000_000)
    await context.respond(f"{len(content.splitlines())} lines.")


async def test_lines() -> None:
    context = testing.FakeContext()
    context.rest.answers["download"] = b"one\ntwo"
    file = models.Attachment(id=models.Snowflake(9), filename="a.txt")

    answers = await testing.run(lines, context, file=file)

    assert answers[0].content == "2 lines."
```

### Which calls the test sees

It sees the methods of objects: `member.kick()`, `channel.send()`, `context.user.send()`. It also sees a function that asks for the [shared client](shared-values.md#what-is-shared-already), with `rest: shared.Shared[restful.RESTClient]`. If your code calls `app.rest` directly, that goes to the real Discord. So in a file that you want to test, use one of the first two ways.

If you have an object of your own, `context.rest.connect(guild)` gives you a copy whose methods end up in `calls` too.

## Commands in chat

`testing.say` writes a message to a bot that has the prefix `!`. It returns the texts of the answers:

```python
@commands.command()
async def times(context: bot.Context, a: int, b: int) -> None:
    """Multiply two numbers."""
    await context.respond(str(a * b))


async def test_times_in_chat() -> None:
    assert await testing.say("!times 2 3", times) == ["6"]
    assert await testing.say("times 2 3", times) == []
    assert await testing.say("!times 2", times) == [
        "`b` is missing. Usage: `!times <a> <b>`"
    ]
```

Behind the text, you can give several commands, and also groups. If a channel stands in the message, the test takes it as a text channel that the person can see. For another kind of channel, use `testing.run` with a `models.Channel`.

### Commands in a group

A command does not know its group. So `testing.run` uses only the command itself, without what the group, a [plugin](plugins.md) or the bot puts around it. Give the whole group to `testing.say`, and its `needs`, checks and hooks run too:

```python
admin = commands.Group("admin", "Look after us", needs=P.MANAGE_GUILD)


@admin.command()
async def rename(context: bot.Context, name: str) -> None:
    """Give the server another name."""
    await context.respond(f"We are {name} now.")


async def test_only_managers_rename() -> None:
    answers = await testing.run(rename, name="Mars")
    refused = await testing.say("!admin rename Mars", admin)

    assert answers[0].content == "We are Mars now."
    assert refused == ["You need these permissions: Manage Server."]
```

## Right clicks and suggestions

`testing.run` cannot use these two, so call them yourself. A right click has the method `run`. Give it a context and what somebody has clicked on. The answers are in the context then:

```python
@commands.user_command("Count the roles")
async def roles(context: bot.Context, member: models.Member) -> None:
    await context.respond(f"{len(member.roles)} roles")


async def test_roles() -> None:
    context = testing.FakeContext()

    await roles.run(context, ben)

    assert context.answers[0].content == "0 roles"
```

For [suggestions](commands.md#suggest-while-someone-types), call `suggest_for` with the name of the option and what somebody has typed:

```python
@commands.command()
async def buy(context: bot.Context, fruit: str) -> None:
    """Buy some fruit."""
    await context.respond(f"One {fruit}.")


@buy.suggests("fruit")
async def suggest_fruit(context: bot.Context, text: str) -> list[str]:
    return [name for name in ("apple", "pear") if text in name]


async def test_suggest_fruit() -> None:
    found = await buy.suggest_for(testing.FakeContext(), "fruit", "pea")

    assert found == ["pear"]
```

## Shared values

Commands can ask for a database or for [settings](settings.md). Give them to the context:

```python
class Coins:
    """Remembers how many coins people have."""

    def __init__(self) -> None:
        self.of: dict[int, int] = {}


@commands.command()
async def balance(context: bot.Context, coins: shared.Shared[Coins]) -> None:
    """See your coins."""
    await context.respond(f"{coins.of.get(context.user.id, 0)} coins")


async def test_balance() -> None:
    coins = Coins()
    context = testing.FakeContext(shared={Coins: coins})
    coins.of[context.user.id] = 50

    answers = await testing.run(balance, context)

    assert answers[0].content == "50 coins"
```

Use a new object for every test. With SQLite, `sqlite3.connect(":memory:")` is a database that exists only for this one test. A [cache](cache.md) goes in as `shared={cache.Cache: memory}`, and `memory.feed(event)` puts something into it.

## Buttons and forms

`testing.click` clicks a button as a person would, with its `needs`, checks and hooks. Behind the button come the context and the state. A button without data needs no state, and without a context, somebody new clicks:

```python
class Order(models.Model, frozen=True, kw_only=True):
    coins: int


@components.button("pay", "Pay", Order)
async def pay(
    context: bot.Context, state: Order, coins: shared.Shared[Coins]
) -> None:
    coins.of[context.user.id] = 0
    await context.update(f"You have paid {state.coins} coins.")


async def test_pay() -> None:
    ada = testing.FakeContext(shared={Coins: Coins()})

    answers = await testing.click(pay, ada, Order(coins=5))

    assert answers[0].content == "You have paid 5 coins."


async def test_only_ada_can_pay() -> None:
    ada = testing.FakeContext()
    other = testing.FakeContext(shared={Coins: Coins()})

    answers = await testing.click(
        pay, other, Order(coins=5), only_for=ada.user
    )

    assert answers[0].content == "This is not for you."
```

You get back what `testing.run` returns too. A message that the click has changed is in the list as well. `only_for` is the same as in `build`. A button that is a class goes in as an object, as in `testing.click(Pay(), ada, Order(coins=5))`.

A menu has `testing.pick`. `picked` is what somebody has picked: for a menu with choices, what your code gets, such as `["r"]`, and for all others the objects:

```python
@components.menu("winner", "Who wins?")
async def pick_winner(context: bot.Context, picked: list[models.User]) -> None:
    await context.update(f"{picked[0]} wins!")


async def test_pick_winner() -> None:
    answers = await testing.pick(pick_winner, picked=[ben])

    assert answers[0].content == "<@5> wins!"
```

For a form, test that the command opens it, and what happens with the text. `context.form` is the form that the person sees, and `testing.submit` sends one. It takes each answer by the name of its field:

```python
@components.form(
    "report",
    "Report a problem",
    fields={"text": components.TextField("What happened?")},
)
async def report(context: bot.Context, text: str) -> None:
    await context.respond(f"Thank you. You wrote {len(text)} letters.")


@commands.command()
async def problem(context: bot.Context) -> None:
    """Tell us what does not work."""
    await context.open_form(report.build())


async def test_a_report() -> None:
    context = testing.FakeContext()
    await testing.run(problem, context)
    assert context.form is not None
    assert context.form.title == "Report a problem"

    answers = await testing.submit(report, context, text="It is broken")
    assert answers[0].content == "Thank you. You wrote 12 letters."


async def test_a_report_needs_a_text() -> None:
    answers = await testing.submit(report)

    assert answers[0].content == '"What happened?" needs an answer.'
```

What the bot or a [plugin](plugins.md) puts around its buttons does not run, because a button does not know them. For pages that people can turn, call `await Rules().open(context)`. The first page is in `context.answers` then.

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

For other events, make the object yourself, and connect it with `context.rest.connect(event)`. If the function asks for the client of the bot, `make_client` gives you one that only writes down its calls:

```python
WELCOME_ID = 1100000000000000000  # The ID of a channel of yours.


async def welcome(
    event: events.GuildMemberAdd, rest: shared.Shared[restful.RESTClient]
) -> None:
    await rest.send_message(WELCOME_ID, f"Welcome, {event}!")


async def test_welcome() -> None:
    context = testing.FakeContext()
    event = events.GuildMemberAdd(user=ben.user, guild_id=models.Snowflake(2))

    await welcome(event, context.rest.make_client(restful.RESTClient))

    assert context.rest.calls == [
        testing.Call(name="send", arguments=(WELCOME_ID, "Welcome, <@5>!"))
    ]
```

If you want to test that the right handler gets the event, use a [`listeners.Dispatcher`][phobos.listeners.Dispatcher]. After `dispatcher.dispatch(event)`, `await dispatcher.finish()` waits until all handlers are done. An error in a handler does not come out of `finish`, because it only goes to the log. So call the handler itself when you test what it does.

A [plugin](plugins.md) that is made with decorators needs nothing special: `testing.run(dice.roll, sides=6)` works. In a class, call the handlers like any other method, and take the commands out of `provide_commands`.

## Timers

Do not wait for a timer in a test. Its function stays a normal function, so just call it. If it asks for a shared value, pass that in:

```python
reminders = ["Drink some water."]


@tasks.every(hours=1)
async def send_next() -> None:
    if reminders:
        print(reminders.pop())


async def test_send_next() -> None:
    await send_next()

    assert reminders == []
```

If you have written a [schedule of your own](timers.md#a-rule-of-your-own), call its `next_after` with some moments. That needs no waiting either.

## The whole bot

`app.check` looks at the whole bot as `app.run` does, but never connects. It finds an [intent](intents.md) that you forgot, a value that nobody shares, or a group without commands:

```python title="main.py"
from phobos import bot
from phobos import events
from phobos import intents

app = bot.Bot(intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS)


@app.listen()
async def greet(event: events.GuildMemberAdd) -> None:
    print("Hello,", event.display_name)


if __name__ == "__main__":
    app.run()
```

```python title="test_main.py"
import main


async def test_the_bot_has_no_mistakes() -> None:
    await main.app.check()
```

If your bot loads plugins in a function, give it to `check` as you do to `run`: `app.check(prepare)`. The function really runs, but what it asks of Discord fails, and no timer runs.

`bot.Bot()` wants a token here too, but any text will do. Write `os.environ.setdefault("DISCORD_TOKEN", "fake")` into a file `conftest.py`. Pytest reads it before the tests.

## What a test cannot tell you

A test of this kind knows nothing about your server. These things show up only in Discord:

- whether the bot has the permissions that it needs, and whether you have turned on its intents in the portal
- how a message looks
- whether Discord accepts everything. Phobos checks the limits that it knows, such as the length of a text, but it does not know all of them.

So have a small server of your own, and try new things there. Other people should not notice your tests.

## What goes wrong

### `async def functions are not natively supported.`

The package `pytest-asyncio` is missing, or pytest does not see `asyncio_mode = "auto"`. Is `pyproject.toml` in the folder in which you start pytest?

### `ModuleNotFoundError: No module named 'dice'`

Pytest looks only in the folder of the test. If your tests are somewhere else, add `pythonpath = ["."]`, as [above](#the-smallest-test).

### `ValueError: The bot has no token. Set the environment variable DISCORD_TOKEN, or write bot.Bot(token).`

The test imports the file that makes the bot. Put the commands into another file, as [above](#the-smallest-test). For a test of [the whole bot](#the-whole-bot), any text will do.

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
