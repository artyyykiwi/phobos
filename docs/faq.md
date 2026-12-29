# Questions and answers

This page answers what people ask most, in a few sentences each, and links to the page that says more. If your bot shows an error, [When something does not work](troubleshooting.md) helps faster. If you do not know a word, look into the [glossary](glossary.md).

## Before you start

### Is Phobos ready to use?

Yes. 0.0.5 is the first stable version. No public name goes away without a warning one version earlier, and the [changelog](changelog.md) says what is new and what to look at.

But Phobos is new. Many bots have used the older libraries for years, and for most questions about them, somebody has written down the answer. For questions about Phobos, there is the [Discord server](https://discord.gg/cQVMqGJdb).

### Which Python do I need?

Python 3.12 or newer. The tests of Phobos run on 3.12, 3.13 and 3.14. You do not have to install Python yourself, because uv does it for you. [Your first bot](tutorial/first-bot.md#1-install-uv) shows how.

### Why is the package called `phobos-discord`?

Because the name `phobos` was taken on PyPI, the place where Python packages come from. The package with that name is a different project. So you install `phobos-discord`, and in your code you write `from phobos import bot`. Do not install both. Each brings a folder called `phobos`, and they would write into the same one.

### Does it work on Windows?

Yes. Version 0.0.2 passed all its tests on Windows. Since then, they run [only on Linux](https://github.com/artyyykiwi/phobos/blob/main/.github/workflows/tests.yml). So if something new does not work on Windows, please [tell us](#i-have-found-a-mistake-what-now). Where a command in the terminal is different, these pages also have the one for PowerShell.

One thing is missing there: Windows has no list of time zones. A timer for nine o'clock in Berlin needs the package `tzdata`, and [Timers](guides/timers.md#every-day-at-nine) has more about such timers.

### I have a bot already. How do I move it?

Write the new one beside the old one, one feature after the other. There is a page for each of these libraries. It has the names of both sides, and the differences that you do not see at once: [discord.py](coming-from-discordpy.md), [hikari](coming-from-hikari.md), [discord.js](coming-from-discordjs.md) and [JDA](coming-from-jda.md).

### What does it cost, and what may I do with it?

It costs nothing, and you may do nearly everything. Phobos has the [MIT license](https://github.com/artyyykiwi/phobos/blob/main/LICENSE). You may use it, change it, and earn money with your bot. If you pass on the code of Phobos, its license text has to go with it. Nobody promises that everything works.

Phobos is not made or supported by Discord, and your bot has to follow Discord's own rules.

### Can Phobos control my own account?

No. A program that runs the account of a person is called a self-bot, and [Discord forbids it](https://docs.discord.com/developers/topics/oauth2#bot-vs-user-accounts), whatever library it uses. A bot has an account of its own, and [you make it](tutorial/first-bot.md#3-create-the-app) in a few minutes.

Something else is allowed: people can [log in to your website with Discord](guides/login.md). Then your program can do [the few things](guides/people.md#ask-for-it) that they have agreed to, such as reading the list of their servers. It cannot write messages as them.

## Write the bot

### Function or class: which one should I take?

Start with functions, because they are shorter. Discord gets the same command from both, and you can mix them in one bot. A class is good for something big, because it can have more methods, and another class can build on it.

[Commands](guides/commands.md#the-smallest-command) and [Events](guides/events.md#choose-your-style) show both styles side by side.

### Does my bot need the Message Content Intent?

Not for slash commands, buttons, menus and forms. You need it if the bot should read what people write in a server, for example for `!ping`.

Without it, the messages still arrive, but the text of most of them is empty. Your bot can always read direct messages and messages that mention it. [Read the text of messages](guides/intents.md#read-the-text-of-messages) has the whole list, and it shows other ways.

### Why does my new command not show up at once?

Often, your Discord app still shows an old copy of the list. Press Ctrl+R on a computer, or Cmd+R on a Mac. On a phone, close the app and open it again.

Phobos uploads your commands after each start, and the log says `Uploaded 3 commands`. If this line is missing, the reason is in the bot, and [this list](guides/commands.md#the-command-is-not-in-discord) helps. While you try things out, you can also give the commands to [one server only](guides/commands.md#when-discord-gets-your-commands). There, a change is visible at once.

### Does my bot need a database?

No. Buttons, menus and forms carry their own data, so they work after a restart without one. You need a file or a database only for what the bot itself has to remember, such as points or reminders.

For a small bot, SQLite is enough, and it is a part of Python. [Settings and storage](tutorial/settings-and-storage.md#keep-the-films-in-a-database) builds a bot with it.

### Why does the bot not remember servers and members?

Because a bot has no cache until you give it one. Many bots never need it: a command or an event already brings the person and the message. Everything else you can ask Discord, for example with `await context.fetch_guild()`. And in a big server, all members together take a lot of memory.

If you need one, write `bot.Bot(cache=cache.Cache())`, with `from phobos import cache` at the top. After that, `app.cache.guilds` knows the servers with their channels and roles. [Cache](guides/cache.md) says what else it can remember, and what it costs.

### Why can I not change an object?

Because an object shows one moment, and several functions can hold the same one. If one of them could change it, the others would be surprised. So `role.name = "Crew"` ends in an error: `AttributeError: immutable type: 'Role'`.

To change the role in Discord, write `role = await role.edit(name="Crew")`. You get a new object with the new name. If you only want a changed copy in your program, take [`models.replace`][phobos.models.replace]. [Models](guides/models.md#objects-do-not-change) explains both.

### What do I do with slow code?

If it waits with `await`, nothing. The bot does other work in the meantime. Code without `await` is different: `time.sleep`, a library such as `requests`, or a long calculation stops the whole bot. Put it into a thread:

```python
def count_words(path: str) -> int:
    """Reads a big file, and has no `await` in it."""
    return len(pathlib.Path(path).read_text(encoding="utf-8").split())


@app.command()
async def words(context: bot.Context) -> None:
    """Count the words of my story."""
    number = await asyncio.to_thread(count_words, "story.txt")
    await context.respond(f"{number} words.")
```

A long calculation still slows the bot down there, because the threads of a program take turns. If you notice it, give the work [a process of its own](how-it-works/voice/packets.md#why-does-a-call-need-a-thread-of-its-own).

`app.rest` and `context` belong to the loop of the bot, so a function in a thread must not use them directly. It can hand the work back to that loop:

```python
def watch(loop: asyncio.AbstractEventLoop) -> None:
    """Runs in a thread, and lets the bot write a message."""
    time.sleep(5)  # The slow part.
    work = app.rest.send_message(channel_id, "The door is open.")
    asyncio.run_coroutine_threadsafe(work, loop).result()


@app.command()
async def guard(context: bot.Context) -> None:
    """Watch the door."""
    await context.respond("I am watching.")
    await asyncio.to_thread(watch, asyncio.get_running_loop())
```

### Can my bot play music from a website?

Not by itself. Phobos plays files, from your computer or from the memory of your program. It has no part that loads songs from a website, and many websites forbid it. For a queue of songs, there is [`voice.Player`][phobos.voice.Player]. If you bring the sound yourself, [`call.play`][phobos.voice.VoiceClient.play] takes any `async` generator that yields it in small pieces. [Voice](guides/voice.md#what-it-can-play) says what such a piece must be.

## Use it with other code

### Can I use only a part of Phobos?

Yes. You need no `bot.Bot`, only the part that does the work:

| You want to | Take | Guide |
| --- | --- | --- |
| post into one channel | [`restful.WebhookClient`][phobos.restful.WebhookClient] | [Webhooks](guides/webhooks.md) |
| do something in Discord from a script or a website | [`restful.RESTClient`][phobos.restful.RESTClient] | [REST calls](guides/rest.md#without-a-bot) |
| hear what happens | [`gateway.GatewayClient`][phobos.gateway.GatewayClient] | [The gateway alone](guides/gateway-alone.md) |
| answer commands from a web server | [`endpoint.InteractionEndpoint`][phobos.endpoint.InteractionEndpoint] | [Commands over HTTP](guides/http-endpoint.md) |
| let people log in to a website | [`oauth.WebLogin`][phobos.oauth.WebLogin] | [Log in with Discord](guides/login.md) |
| play or hear sound | [`voice.join`][phobos.voice.join] | [Voice](guides/voice.md#without-a-bot) |

Two of them need a second part: voice gets its ticket for a call over the gateway, and commands over HTTP get their answers from the `RESTClient`. The guides show how.

The package is always the same. Only voice, sound files and commands over HTTP need [something extra](how-it-works/phobos-inside.md#what-comes-from-others).

### Can the bot and a website run in one program?

Yes. Start the bot with `await app.start()` and not with `app.run()`, so that both share one event loop. Then the website can use `app.rest` directly. In both of these examples, `app` is your bot, `channel_id` is the ID of a channel, and there is no `app.run()` any more:

=== "aiohttp"

    ```python
    import asyncio

    from aiohttp import web

    from phobos import logs


    async def ring(request: web.Request) -> web.Response:
        """Runs when somebody opens the page."""
        await app.rest.send_message(channel_id, "Somebody rings the bell.")
        return web.Response(text="Ding dong!")


    async def main() -> None:
        """Runs the website, and the bot beside it."""
        logs.setup()
        website = web.Application()
        website.router.add_get("/", ring)
        runner = web.AppRunner(website)
        await runner.setup()
        try:
            await web.TCPSite(runner, "localhost", 8080).start()
            await app.start()
        finally:
            await runner.cleanup()
    ```

    Write `asyncio.run(main())` as the last line of the file. aiohttp is there already, because Phobos uses it too.

=== "FastAPI"

    <!-- unchecked: The tests of Phobos do not install FastAPI. -->

    ```python
    import asyncio
    from collections.abc import AsyncGenerator
    import contextlib
    import logging

    import fastapi

    from phobos import errors
    from phobos import logs


    async def run_bot() -> None:
        try:
            await app.start()
        except errors.PhobosError:
            logging.exception("The bot has ended, but the website goes on")


    @contextlib.asynccontextmanager
    async def lifespan(website: fastapi.FastAPI) -> AsyncGenerator[None]:
        logs.setup()
        task = asyncio.create_task(run_bot())
        yield
        task.cancel()
        await asyncio.wait([task])


    website = fastapi.FastAPI(lifespan=lifespan)


    @website.get("/")
    async def ring() -> str:
        await app.rest.send_message(channel_id, "Somebody rings the bell.")
        return "Ding dong!"
    ```

    Start it like every FastAPI program, but with only one worker. Each worker runs a bot of its own, so with two of them the bot answers every message twice.

[Run it inside a program of your own](guides/bot.md#run-it-inside-a-program-of-your-own) says what `app.start()` leaves to you. If the website needs only commands and no events, there is another way, without a second connection: [Commands over HTTP](guides/http-endpoint.md).

### Can people log in to my website with Discord?

Yes. [Log in with Discord](guides/login.md) has a whole website for it, and you do not even need a bot. If your bot has a dashboard, [Act for a person](guides/people.md#make-calls) shows how it finds the servers that somebody may manage.

### Can one program run two bots?

Yes. Make one `bot.Bot` for each token, and start them together with `await asyncio.gather(first.start(), second.start())`. Every object remembers the bot that has brought it, so `await role.delete()` always uses the right one.

But they end together. If Discord refuses one of them, for example because its token is wrong, `gather` raises the error, the program ends, and the other bot goes offline too. If that must not happen, start two programs.

### How do I make a call that Phobos does not know?

With `app.rest.request`. It takes the method and the path from [Discord's documentation](https://docs.discord.com/developers/reference), and returns the answer as bytes. The [limits](how-it-works/rest.md#why-there-are-limits) work as in every other call:

```python
raw = await app.rest.request("GET", "/gateway/bot")
print(raw.decode())
```

`request` sends exactly what you give it. So if you send a message this way, nothing stops an `@everyone` in it. [REST calls](guides/rest.md#a-call-that-phobos-does-not-know) shows how to make an object out of the answer.

### How do I test my bot without Discord?

With `testing.run`. It uses a command as a person would, and gives you the answers. You need no token and no connection:

```python
@app.command()
async def add(context: bot.Context, a: int, b: int) -> None:
    """Add two numbers."""
    await context.respond(str(a + b))


async def test_add() -> None:
    answers = await testing.run(add, a=2, b=3)

    assert answers[0].content == "5"
```

[Testing](guides/testing.md) goes on with buttons, events and permissions.

## When people use your bot

### Where can my bot run?

On any computer that is always on and has Python 3.12 or newer. The smallest Linux server that you can rent is enough for a small bot. The bot calls Discord, and never the other way round, so you need no domain and no open port. [Keep it running](tutorial/running-it.md) has every step, with systemd or with Docker.

### How do I update Phobos?

Run this in the folder of your bot:

=== "uv"

    ```bash
    uv sync --upgrade-package phobos-discord
    ```

=== "pip"

    ```bash
    pip install --upgrade phobos-discord
    ```

    If you use an extra, name it here too: `"phobos-discord[voice]"`, with the quotes. Otherwise pip does not look at the packages of the extra.

Read the [changelog](changelog.md) first, because names can still change. After the update, run your [tests](guides/testing.md), and start the bot once on your own computer. uv writes the new version into `uv.lock`, so take this file along when you [bring the change to your server](tutorial/running-it.md#a-new-version).

### How many servers can a bot have before it needs shards?

Fewer than 2,500. From that number on, Discord does not accept a bot with only one connection any more. Start to prepare at about 2,000. It is not much work: a few lines at the top of the program change, and your commands and handlers stay as they are. [Sharding](guides/sharding.md) shows it, and also how you try it with a small bot.

### What does Phobos do with my token?

It sends it to Discord, and to nobody else. The token never stands in the log or in an error of Phobos. Phobos itself talks only to Discord. It does not count or report what you do with it.

The rest is up to you: keep the token out of your code, out of Git and out of screenshots. [Security](guides/security.md#the-token) says what to do if somebody has seen it.

## Help

### Where can I ask something?

In the [Discord server of Phobos](https://discord.gg/cQVMqGJdb). Show your code and the whole error, but never your token.

### I have found a mistake. What now?

Tell us in [the issues on GitHub](https://github.com/artyyykiwi/phobos/issues). A few lines of code that show the mistake help most, together with the log and the versions of Phobos and Python. The log says both when the bot starts. Is it something that people could use to do harm? Then do not write it there, but [report it in private](contributing.md#report-a-security-problem). If you want to repair it yourself, read [Help with Phobos](contributing.md).
