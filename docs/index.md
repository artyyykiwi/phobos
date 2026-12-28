# Phobos

![An async Discord framework for Python. One package, every part works alone.](assets/banner.webp){ width="1600" height="450" }

Phobos is a Python library for Discord bots. You write functions, and Phobos calls them when somebody uses a command, clicks a button or writes a message.

--8<-- "state.md"

## The smallest bot

```python title="bot.py"
--8<--
examples/ping.py:7
--8<--
```

This is the whole program. It answers the command `/ping`, and it answers people who mention the bot. [Your first bot](tutorial/first-bot.md) explains every line and shows how to bring the bot into your server.

## What you get

- **Your own style.** A command can be a function or a class, and Discord gets the same command from both. Events have several styles too.
- **Early mistakes.** If a command has no description or an unknown type, you see an error when the program starts, not when somebody uses the command. The error says how to fix it.
- **No accidental pings.** When your bot repeats what somebody wrote, `@everyone` in that text does not ping anybody.
- **Buttons that survive.** A button carries its data in the message. It still works after you start the bot again.
- **Objects that act.** `guild.create_role(...)`, `member.ban(...)` and `message.reply(...)` do what they say.
- **Help from your editor.** Everything has a type. Your editor can complete names and find mistakes while you write.

Here is one command in both styles. It belongs below `app = bot.Bot()`. At the top, the file also needs `import random`, and `from typing import Annotated` for the function or `from phobos import commands` for the class.

=== "Function"

    ```python
    @app.command()
    async def roll(
        context: bot.Context, sides: Annotated[int, "How many sides"] = 6
    ) -> None:
        """Roll a die."""
        await context.respond(f"You rolled {random.randint(1, sides)}.")
    ```

=== "Class"

    ```python
    class Roll(commands.Command):
        name = "roll"
        description = "Roll a die"
        sides = commands.integer("How many sides", default=6)

        async def run(self, context: bot.Context) -> None:
            number = random.randint(1, self.sides)
            await context.respond(f"You rolled {number}.")


    app.add(Roll())
    ```

## Take only a part

You do not need a whole bot for everything. Each part of Phobos also works alone. This sends one message through a webhook, for example when a backup is done:

```python title="backup.py"
import asyncio
import os

from phobos import restful


async def main() -> None:
    async with restful.WebhookClient(os.environ["WEBHOOK_URL"]) as hook:
        await hook.send("The backup is done.")


asyncio.run(main())
```

## Install

You need Python 3.12 or newer. If you use uv in a new folder, run `uv init --bare --python 3.14` there first.

--8<-- "install.md"

## Where to go next

| You want to | Start here |
| --- | --- |
| write your first bot | [Your first bot](tutorial/first-bot.md) |
| keep order in a server | [Moderation](guides/moderation.md) |
| let people log in to your website | [Log in with Discord](guides/login.md) |
| move a bot from another library | Coming from [discord.py](coming-from-discordpy.md), [hikari](coming-from-hikari.md), [discord.js](coming-from-discordjs.md) or [JDA](coming-from-jda.md) |
| understand one topic well | [The guide to `Bot`](guides/bot.md), and the other guides beside it |
| know what happens behind your code | [How Discord works](how-it-works/index.md) |
| look up a class or a function | [The reference](reference/index.md) |
| find out why something does not work | [When something does not work](troubleshooting.md) |
| ask something | [The Discord server of Phobos](https://discord.gg/cQVMqGJdb) |
| report a mistake | [The issues on GitHub](https://github.com/artyyykiwi/phobos/issues) |
