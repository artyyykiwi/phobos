# Types

A type says what kind of thing something is. In `sides: int`, the type is `int`, so `sides` is a whole number. In a bot with Phobos, types do two jobs:

- **Phobos reads some of them.** They say which event a function hears, and what people can enter in a command.
- **Your tools read all of them.** An editor shows what an object can do, and a type checker finds mistakes before you start the bot.

You do not have to check your types. But it takes a few seconds, and it finds mistakes that would otherwise wait until somebody uses the command.

## See what it finds

This bot has two mistakes. Python starts it without a word:

<!-- unchecked: It is wrong on purpose. -->

```python title="bot.py"
from phobos import bot
from phobos import events

app = bot.Bot()


@app.listen()
async def greet(event: events.MessageCreate) -> None:
    if event.contnt == "hello":
        event.respond("Hello!")


app.run()
```

Mypy is a program that checks types. Install it beside your bot, and run it:

=== "uv"

    ```bash
    uv add --dev mypy
    uv run mypy --strict bot.py
    ```

=== "pip"

    ```bash
    pip install mypy
    mypy --strict bot.py
    ```

It names both, with the line:

```text
bot.py:9: error: "MessageCreate" has no attribute "contnt"; maybe "content"?  [attr-defined]
bot.py:10: error: Value of type "Coroutine[Any, Any, Message]" must be used  [unused-coroutine]
bot.py:10: note: Are you missing an await?
```

The first is a word with a letter too few. The second is an `await` that is missing, so the bot would never answer. Without a type checker, you would see the first one in the log, but only after somebody has written a message.

If you do not want to write `--strict` each time, put it into the file `pyproject.toml`:

```toml title="pyproject.toml"
[tool.mypy]
strict = true
explicit_package_bases = true
```

The last line is for a bot with [plugins in a folder](plugins.md). Mypy looks only at the files that you name and at those that they import, and your `bot.py` does not import its plugins. So check the whole folder, with a dot in the place of the file: `uv run mypy .`, or `mypy .` with pip.

Pyright works too, and it is what many editors use. The tests of Phobos run both.

## The types that Phobos reads

These types change what your bot does:

| Where | Example | What it means |
| --- | --- | --- |
| a function with `@app.listen()` | `event: events.MessageCreate` | [the event](events.md) that it hears |
| an option of a command | `sides: int` | [what people can enter](commands.md#options) |
| an option with a description | `song: Annotated[str, "Which song"]` | `Annotated` is the type, and then something about it. For [limits](commands.md#set-limits), it can also be `commands.integer(...)` |
| an option that can be empty | `note: str | None = None` | text, or nothing |
| a menu | `picked: list[models.User]` | [what people can pick](components.md#people-roles-and-channels) |
| any function | `bank: shared.Shared[Bank]` | [something that the bot shares](shared-values.md) |

Phobos reads them when you start the bot, so they have to exist then. Import them in the normal way:

```python title="report.py"
from phobos import bot
from phobos import events


def add_to(app: bot.Bot) -> None:
    @app.listen()
    async def note(event: events.MessageDelete) -> None:
        print("Somebody deleted a message in", event.channel_id)
```

Some tools offer to move an import below `if TYPE_CHECKING:`. Python does not run what stands there, so Phobos cannot find the type. Tell the tool to leave these imports where they are. In Ruff, the rules with `TC` do this.

## When something can be `None`

This is the complaint that you will see most often:

```text
bot.py:14: error: Item "None" of "Member | None" has no attribute "roles"  [union-attr]
```

`Member | None` means that it is a member, or nothing. `context.member` is `None` in a direct message, because there are no members. The type checker wants you to think about this case. An `if` is enough:

```python
@app.command()
async def roles(context: bot.Context) -> None:
    """Count your roles."""
    if context.member is None:
        await context.respond("You have roles only in a server.")
        return
    await context.respond(f"You have {len(context.member.roles)} roles.")
```

Below the `if`, the type checker knows that there is a member.

Many fields of Discord's objects can be `None`, because Discord does not always send them. For many of them, the [reference](../reference/index.md) says what `None` means.

## Types in a class

A command as a class needs no types for its options. The functions such as `commands.integer` bring them:

```python
class Hug(commands.Command):
    name = "hug"
    description = "Give someone a hug"
    who = commands.member("Who gets it")
    times = commands.integer("How often", default=1)
    reason = commands.string("Why", default=None)

    @override
    async def run(self, context: bot.Context) -> None:
        assert_type(self.who, models.Member)
        assert_type(self.times, int)
        assert_type(self.reason, str | None)
        await context.respond(f"{self.who} " * self.times)
```

`assert_type` is only there to show what the type checker sees. It does nothing in a running program.

`@override` says that the class of Phobos has this method too. If you write `async def rum`, the type checker notices it. You can leave `@override` out, and the command works the same.

## Types for your own functions

When you take a part of a command into a function of its own, you need a name for what goes in:

| Thing | Type |
| --- | --- |
| the context of a command, a button or a form | `bot.Context`. `plugins.Context` and `interactions.Context` are the same class |
| a message, a member, a channel, a server | `models.Message`, `models.Member`, `models.Channel`, `models.Guild` |
| a message that you want to send | `layouts.Message` |
| what you pass on to `respond`, such as `embeds=` | `**parts: Unpack[models.MessageParts]` |
| the bot, and its calls to Discord | `bot.Bot`, `restful.RESTClient` |
| an ID | `int` |
| a check | `hooks.Check` |
| what a function for suggestions returns | `commands.Suggestions` |

```python
async def praise(
    context: bot.Context,
    who: models.Member,
    **parts: Unpack[models.MessageParts],
) -> None:
    await context.respond(f"Well done, {who}!", **parts)


async def find_name(rest: restful.RESTClient, user_id: int) -> str:
    user = await rest.get_user(user_id)
    return user.display_name
```

Every ID of Discord is an `int`, only with a few more abilities. The IDs that people pick in a command are more exact: `commands.UserId`, `commands.ChannelId` or `commands.RoleId`. If a function of yours takes a `commands.UserId`, the type checker notices when you give it a channel by mistake.

## What a type checker cannot see

- Limits, such as `min_value=2`. Phobos and Discord look after them.
- Whether something was shared, and whether the bot has the right [intent](intents.md). Phobos looks at that at the start.
- Whether the bot has a permission. Only Discord knows that.

For all this, write [tests](testing.md).

## What goes wrong

The first ones come from Mypy. The last one comes from Phobos.

### `Cannot find implementation or library stub for module named "phobos"`

Mypy is looking in another Python than the one with Phobos. Install it in the same place as your bot, and start it with `uv run mypy`. An editor has a setting for this: choose the Python in the folder `.venv` of your project.

### `Source file found twice under different module names: "films" and "features.films"`

Your plugins are in a folder, and Mypy does not know from where it should count. Write `explicit_package_bases = true` into `pyproject.toml`, [as above](#see-what-it-finds).

### `Function is missing a type annotation`

With `--strict`, every parameter needs a type, and every function says what it returns. For a function that returns nothing, this is `-> None`.

### `Unexpected keyword argument "privat" for "respond" of "Context"; did you mean "private"?`

A word is written wrong. Python would notice it too, but only when somebody uses the command.

### `Too many positional arguments for "Message"`

Most values in Phobos need their name in front: `layouts.Message("Hi", embeds=[report])`, and not `layouts.Message("Hi", [report])`.

### `Argument 1 to "__call__" of "Registrar" has incompatible type`

The decorator names another event than the function. You also see it if you write two decorators above one function that takes both events. Such a function works, but Mypy does not understand it. Add it with [`app.subscribe`](events.md#several-events-in-one-function) instead.

### `Property "name" defined in "Role" is read-only`

Objects from Discord cannot be changed. To change the role in Discord, use `await role.edit(name="...")`. For a changed copy in your program, there is [`models.replace`][phobos.models.replace].

### `Incompatible return value type (got "Member | bool | None", expected "bool")`

Take this one seriously in a check. A check that returns `None` [lets people in](permissions-and-checks.md#a-check-of-your-own). Write `context.member is not None and ...`.

### `greet: Python does not know 'database_lib' in the type of 'database'. Import or define it at the top of the file, not under TYPE_CHECKING.`

This one stops the bot. The import of the type stands below `if TYPE_CHECKING:`, or it is missing. Move it to the other imports.

--8<-- "help.md"

## Next

- [Commands](commands.md#options) lists all types for options.
- [Models](models.md) shows what the types in `models` can do.
- [Testing](testing.md) finds the mistakes that no type can show.
