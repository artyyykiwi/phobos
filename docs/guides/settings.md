# Settings

A bot needs values that change: the ID of a channel, a text, a price. Put them into a file instead of writing them into the code. Then you can change them without searching for them. Phobos reads such a file and checks it before the bot connects.

## The smallest settings

Make two files next to each other. The first one is `bot.toml`:

```toml title="bot.toml"
news_channel_id = 1100000000000000000
greeting = "Welcome!"
```

The second one is the bot:

```python title="bot.py"
import pathlib

from phobos import bot
from phobos import models
from phobos import settings


class Config(models.Model, frozen=True, kw_only=True):
    news_channel_id: int
    greeting: str = "Hello!"


config = settings.load(pathlib.Path(__file__).with_name("bot.toml"), Config)
app = bot.Bot()


@app.command()
async def hello(context: bot.Context) -> None:
    """Say hello."""
    await context.respond(config.greeting)


app.run()
```

- The file is written in [TOML](https://toml.io), a simple language for settings. Each line has a name and a value.
- The class says which settings there are. `news_channel_id: int` has to be in the file. `greeting: str = "Hello!"` can be left out, and then it is `"Hello!"`.
- `settings.load` reads the file and gives you an object of your class. Your editor knows its names, so `config.greting` is an error while you write.
- `frozen=True` means that nobody can change the settings while the bot runs. `kw_only=True` lets you write the lines in any order.
- `pathlib.Path(__file__).with_name("bot.toml")` is the file next to `bot.py`. With only `"bot.toml"`, Python would look in the folder in which you have started the bot.

## The token stays out of the file

The file above has no token in it, because `bot.Bot()` reads it from the environment variable `DISCORD_TOKEN`. So you can show `bot.toml` to others, or put it on GitHub. [Your first bot](../tutorial/first-bot.md#7-start-it) shows how to set the variable.

Do you have another secret, such as the password of a database? Then write the name of a variable into the file: `${...}`. Phobos puts its value there. It works in every text of the file, also with something around it:

```toml
database = "postgresql://bot:${DATABASE_PASSWORD}@localhost/bot"
```

If you keep your secrets in a file `.env`, Phobos does not read this file, but uv does: `uv run --env-file .env bot.py`. [Settings and storage](../tutorial/settings-and-storage.md#the-token-stays-secret) shows how to make one.

Give everything secret the type [`models.Secret`][phobos.models.Secret] and not `str`. A normal text appears when you print the settings, or in an error. A secret does not:

```python
secret = models.Secret("do-not-show-me")
print(secret)  # Secret('***')
print(secret.reveal())  # do-not-show-me
```

Everything in Phobos that needs a secret takes a `Secret` as it is, such as `bot.Bot` and `restful.WebhookClient`. For other libraries, such as a database, call `.reveal()` right where you need it.

## Settings in plugins

A [plugin](plugins.md) is in another file, and it should not read the settings again. Share them once in `bot.py`:

```python
app.share(Config, config)
```

Then each command can ask for them by their type:

=== "Function"

    ```python
    plugin = plugins.Plugin("greetings")


    @plugin.command()
    async def hello(
        context: plugins.Context, config: shared.Shared[Config]
    ) -> None:
        """Say hello."""
        await context.respond(config.greeting)
    ```

=== "Class"

    ```python
    class Greetings(plugins.Plugin):
        name = "greetings"

        @override
        def provide_commands(self) -> Sequence[commands.AnyCommand]:
            return [commands.command()(self.hello)]

        async def hello(
            self, context: plugins.Context, config: shared.Shared[Config]
        ) -> None:
            """Say hello."""
            await context.respond(config.greeting)


    plugin = Greetings()
    ```

For this, the class `Config` has to be in a file of its own, such as `config.py`. The bot and the plugins import it from there. [Shared values](shared-values.md) tells you more.

## Numbers, lists and tables

The types in your class say what may stand in the file. Here is a bigger `bot.toml`:

```toml
database = "postgresql://bot:${DATABASE_PASSWORD}@localhost/bot"
owners = [1100000000000000000, 1100000000000000001]
cooldown = 5
morning = 09:00:00

[welcome]
channel_id = 1100000000000000002
text = "Welcome on board, {name}!"

[prices]
sword = 100
shield = 80
```

And this is the class for it:

```python title="config.py"
import datetime
from typing import Annotated

import msgspec

from phobos import models


class Welcome(models.Model, frozen=True, kw_only=True):
    channel_id: int
    text: str = "Hello, {name}!"


class Config(models.Model, frozen=True, kw_only=True):
    database: models.Secret
    owners: tuple[int, ...] = ()
    cooldown: Annotated[int, msgspec.Meta(ge=1, le=60)] = 5
    morning: datetime.time | None = None
    welcome: Welcome | None = None
    prices: dict[str, int] = {}
```

| In the class | In the file |
| --- | --- |
| `str`, `int`, `float`, `bool` | `"text"`, `5`, `0.5`, `true` or `false` |
| `tuple[int, ...]` | a list, such as `[1, 2, 3]` |
| `datetime.time`, `datetime.date` | `09:00:00`, `2027-01-31` |
| another class of yours | a table: `[welcome]`, and its values below |
| `dict[str, int]` | a table whose names you do not know before |
| `Welcome | None = None` | a table that can be left out |
| `Annotated[int, msgspec.Meta(ge=1, le=60)]` | a number from 1 to 60. `ge` means "greater or equal", and `le` means "less or equal". |

Write the tables at the end of the file. In TOML, everything below `[welcome]` belongs to `welcome`, until the next `[...]`.

A value from the environment is always a text. If the class asks for a number, Phobos makes one: `cooldown = "${COOLDOWN}"` works.

## Mistakes appear before the bot starts

`settings.load` does not ignore a line that it does not know, because this is nearly always a typing mistake. Look at this file:

```toml
database = "postgresql://bot:${PASSWORD}@localhost/bot"
coldown = 10

[welcome]
chanel_id = 1100000000000000002
```

It has three mistakes, and one `SettingsError` tells you all of them. This is its text, with a line for each mistake:

```text
bot.toml: `database` needs the environment variable PASSWORD, but it is not set.
`coldown` is unknown. Did you mean cooldown?
`welcome.chanel_id` is unknown. Did you mean channel_id?
```

The error names the settings, but never their values. So you can show it to somebody who helps you. In code, `error.problems` has the sentences one by one.

If you want to check something that a type cannot say, do it right after loading:

```python
def check(owners: tuple[int, ...]) -> None:
    if not owners:
        raise ValueError("bot.toml: `owners` needs at least one ID.")


check((1100000000000000000,))
```

## One file for testing, one for real

Many people have two bots: one to try things, and one that others use. Give each one its own token and its own file, and choose the file with an environment variable:

```python
def load_config() -> Config:
    name = os.environ.get("BOT_SETTINGS", "bot.toml")
    path = pathlib.Path(__file__).with_name(name)
    return settings.load(path, Config)
```

Without the variable, the bot takes `bot.toml`. With `BOT_SETTINGS=real.toml`, it takes the other one.

## What does not belong into this file

- **What people choose in their server**, such as the channel for greetings. That changes while the bot runs, and it is different in each server. Keep it in a database.
- **What the bot writes itself**, such as points or reminders. Phobos only reads the file. [Timers](timers.md#once-but-later) has a small example with a database.
- **The code of your bot.** A setting is for things that somebody wants to change without knowing Python.

To use new settings, restart the bot. The file is read only once.

## What goes wrong

### `SettingsError: bot.toml: No such file or directory. Phobos looked in /home/ada.`

You have written only a name, and the bot was started in another folder. Use `pathlib.Path(__file__).with_name("bot.toml")`.

### `` `database` needs the environment variable DATABASE_PASSWORD, but it is not set.``

The terminal in which you start the bot does not know the variable. Set it in the same window, and start the bot there again.

### `` `news_channel_id` is missing.``

The class wants a setting that is not in the file. Add it, or give it a value in the class, such as `prefix: str = "!"`. If the line is there, look at what is above it. Maybe it belongs to a table such as `[welcome]`.

### `Nobody can read this as TOML. Invalid value (at line 1, column 9).`

The error says where to look. Mostly, a text has no `"` around it.

### `` `prefix`: Expected `str`, got `int`.``

`prefix = 5` is a number, and the class wants a text. Write `prefix = "5"`.

### `` `cooldown`: Expected `int` <= 60.``

The number is outside of what `msgspec.Meta` allows in your class.

### `` `prefix` has a `${` that names no variable.``

After `${` comes a name and then a `}`, such as `${DATABASE_PASSWORD}`. A `$` alone is allowed, as in `"5$"`.

--8<-- "help.md"

## Next

- [Shared values](shared-values.md): give settings, a database or a client to everything in your bot
- [Security](security.md): what else keeps your bot safe
- [`settings.load`][phobos.settings.load] in the reference
