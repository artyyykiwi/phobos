# Your first bot

On this page you make a bot that answers the command `/ping`. You start with nothing, and at the end the bot runs on your computer.

You need:

- an account on Discord
- a server where you may add a bot. Your own server is best. To make one, press the **+** below your servers in Discord.
- a terminal, which is the window where you type commands. On Windows, take PowerShell.
- an editor for text files, such as VS Code

You do not have to install Python. The tool in step 1 does it for you.

--8<-- "state.md"

## 1. Install uv

[uv](https://docs.astral.sh/uv/) installs Python and Python packages. Run this in your terminal:

=== "Linux and macOS"

    ```bash
    curl -LsSf https://astral.sh/uv/install.sh | sh
    ```

=== "Windows"

    ```powershell
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    ```

Close the terminal and open a new one. If `uv --version` shows a number, it worked.

## 2. Make a folder for the bot

```bash
uv init --bare --python 3.14 my-bot
cd my-bot
```

The first line makes the folder `my-bot` in the place where your terminal is. That is usually your home folder. If you do not have Python 3.14 or newer, uv downloads it. The second line goes into the folder.

Now add Phobos to it:

--8<-- "install.md"

Stay with uv for this page. The folder now has a file `pyproject.toml`. It lists what your bot needs.

## 3. Create the app

Discord calls a program that talks to it an app. Your bot is one part of an app.

1. Open the [Developer Portal](https://discord.com/developers/applications) and log in.
2. Press **Create App**. Type a name. This is also the first name of your bot.
3. Press **Create**.

You now see the settings of your app, with a list of pages on the left.

## 4. Get the token

The token is the password of your bot. Your program shows it to Discord to prove who it is.

1. Open the page **Bot**.
2. Under **Token**, press **Reset Token**.
3. Copy the token. Discord shows it only once. If you lose it, press **Reset Token** again.

!!! danger "Never show the token to anybody"

    Whoever has the token can do everything that your bot can do. Do not write it into your program, and do not send it to a friend. If somebody has seen it, press **Reset Token**. The old one stops working at once.

## 5. Bring the bot into your server

1. Open the page **Installation**.
2. Under **Installation Contexts**, choose only **Guild Install**. Discord's word for a server is guild, and you will often see it in code.
3. Under **Install Link**, choose **Discord Provided Link**.
4. Under **Default Install Settings**, add the scopes `applications.commands` and `bot`. The first one is for commands like `/ping`. The second one adds the bot as a member of the server.
5. A menu for permissions appears. Choose **Send Messages**.
6. Save the changes.
7. Copy the install link and open it in your browser. Choose your server, and confirm.

The bot is now in the list of members. It is offline, because your program does not run yet.

## 6. Write the program

Make a file with the name `bot.py` in the folder `my-bot`, and put this into it:

```python title="bot.py"
import os

from phobos import bot
from phobos import interactions

app = bot.Bot(os.environ["DISCORD_TOKEN"])


@app.command()
async def ping(context: interactions.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


app.run()
```

## 7. Start it

First, give the token to your terminal. Run this, paste the token, and press Enter:

=== "Linux and macOS"

    ```bash
    read -rs DISCORD_TOKEN && export DISCORD_TOKEN
    ```

    The terminal does not show what you paste.

=== "Windows"

    ```powershell
    $env:DISCORD_TOKEN = Read-Host "Token"
    ```

The terminal keeps the token until you close it. In a new terminal, go into the folder with `cd my-bot`, and do this step again.

Now start the bot:

```bash
uv run bot.py
```

The terminal shows a small moon, because Phobos is a moon of Mars. Below it, a log says what the bot does:

```text
2026-12-27 12:31:05 INFO    phobos.bot       Phobos 0.0.1 on Python 3.14.6
2026-12-27 12:31:05 INFO    phobos.gateway   Connecting to Discord
2026-12-27 12:31:06 INFO    phobos.gateway   Connected to Discord
2026-12-27 12:31:06 INFO    phobos.bot       Online as my-bot in 1 server
2026-12-27 12:31:06 INFO    phobos.bot       Uploaded 1 command
```

Now the bot is online in your server. Write `/ping` there, choose the command of your bot from the list, and press Enter. The bot answers:

```text
Pong!
```

To stop the bot, press Ctrl+C in the terminal. The bot is online only while your program runs.

## The program, line by line

```python
import os

from phobos import bot
from phobos import interactions
```

`import` loads what the program uses. `os` is a part of Python. `bot` and `interactions` are parts of Phobos. You always import a part and then write its name in front, as in `bot.Bot`.

```python
app = bot.Bot(os.environ["DISCORD_TOKEN"])
```

This makes your bot and gives it the name `app`. `os.environ["DISCORD_TOKEN"]` reads the token that you gave to the terminal. So the token is not in the file, and you can show the file to others. The bot does not connect yet.

```python
@app.command()
async def ping(context: interactions.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")
```

This is the command:

- `@app.command()` tells the bot that the function below it is a command.
- `async def ping` starts a function. Its name is the name of the command. With `async`, the bot can do other work while one command waits for something.
- `context` tells you who used the command and where, and it lets you answer. `context.user` is the person. The reference shows [all that a context can do][phobos.interactions.Context].
- The text in `"""` is the description of the command. Discord shows it in the list of commands.
- `context.respond("Pong!")` sends the answer. Write `await` in front of everything that talks to Discord. Without it, nothing is sent.

```python
app.run()
```

This connects the bot to Discord and tells Discord which commands it has. The line runs until you stop the bot, so it must be the last one.

## Answer a mention

A bot can also react to what happens in the server. Discord calls that an event. This program has one more function, and it answers when somebody writes a message that mentions the bot:

```python title="bot.py"
--8<--
examples/ping.py:7
--8<--
```

`@app.listen()` tells the bot to call the function for every event of the type after `event:`. Here it is [`events.MessageCreate`][phobos.events.MessageCreate], a new message.

The `if` skips two kinds of messages: those from other bots, and those that do not mention yours. `app.me` is the bot itself. Without the first check, two bots could answer each other without an end.

Stop the bot, change the file, and start it again. Then write a message with `@` and the name of your bot.

## See more, or less

The log tells the story of your bot in a few lines. When something is strange and you want to see every step, make the bot like this:

```python
app = bot.Bot(os.environ["DISCORD_TOKEN"], logs="DEBUG")
```

Without the moon and the log, it is `logs=None, banner=False`. The log never holds your token or what people write.

## What goes wrong

The last line of an error is the most useful one. Look for it here.

### `Failed to spawn: bot.py` or `No pyproject.toml found`

The terminal is in another folder. Go into the folder of your bot with `cd my-bot`, and run the line again. If you are there already, look if your file is really called `bot.py`.

### `KeyError: 'DISCORD_TOKEN'`

The terminal does not know the token. Do the first part of [step 7](#7-start-it) again, in the same window where you start the bot.

### `The token is missing, or it has a space`

The terminal has something, but it is not a token. Copy the token again, and paste nothing else.

### `The token is wrong`

Discord does not know this token. Maybe you have pressed **Reset Token** since then, or you have copied another value, such as the public key. Get a new one as in [step 4](#4-get-the-token).

### `ImportError: cannot import name 'bot'`

You have an older version of Phobos. Run `uv remove phobos-discord`, and then the `uv add` line of [step 2](#2-make-a-folder-for-the-bot) again. Without the first line, uv keeps the old version. If one of your own files is called `phobos.py`, give it another name too.

### `Hash mismatch for phobos-discord`

Phobos has changed since you installed it. Run `uv remove phobos-discord` first, and then the `uv add` line again.

### `ping: it has no description.`

The command needs a text that people see in Discord. Write it in `"""` as the first line of the function.

### The bot answers `Done.` and not `Pong!`

You forgot the `await` in front of `context.respond`. The terminal says so too: `coroutine 'Context.respond' was never awaited`.

### The bot answers `Something went wrong.`

There is a mistake inside your function. People in Discord see only this sentence. The terminal shows the whole error, and which line it comes from.

### Discord does not show `/ping`

- Does the program still run, without an error in the terminal?
- Press Ctrl+R in Discord, or start the Discord app on your phone again. It sometimes keeps an old list of commands.
- Is the bot in the list of members? If not, do [step 5](#5-bring-the-bot-into-your-server) again.

### Discord says that the app did not respond

Your program does not run, or it was busy for more than three seconds. Look into the terminal.

## Next

Your bot has one command, and it always says the same. The [next page](commands.md) gives commands options, so that people can tell the bot what they want.
