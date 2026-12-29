# When something does not work

This page starts with what you see, and leads you to the reason and the cure. Begin with the first part, because it often tells you enough. Then go to the part that fits.

| What is wrong? | Go to |
| --- | --- |
| There is an error, and the program ends | [The bot does not start](#the-bot-does-not-start) |
| The bot is online, but a slash command is missing or silent | [A slash command does not work](#a-slash-command-does-not-work) |
| `!ping` gets no answer | [A chat command does not answer](#a-chat-command-does-not-answer) |
| A click or a form does nothing | [A button, a menu or a form does not work](#a-button-a-menu-or-a-form-does-not-work) |
| The bot does not know members, or who is online | [Members are missing](#members-are-missing) |
| The log has a number such as 403 or 404 | [Discord says no](#discord-says-no) |
| A message does not arrive | [A message is refused](#a-message-is-refused) |
| A plugin is not there, or a change has no effect | [A plugin does not load](#a-plugin-does-not-load) |
| Nobody hears the bot in a call | [Voice does not work](#voice-does-not-work) |
| Everything takes long, or the connection breaks | [The bot is slow or loses its connection](#the-bot-is-slow-or-loses-its-connection) |
| Something should have happened at nine | [A timer did not run](#a-timer-did-not-run) |
| People cannot log in to your website | [Log in with Discord](guides/login.md#what-goes-wrong) |

## Look first

**Look into the terminal.** People in Discord see only a short sentence. The terminal has the whole story. If there is an error, read its last line first, because it says what happened. The lines above it say where, so look for the name of your own file. [Errors and logging](guides/errors-and-logging.md#you-get-a-lot-for-free) shows an example.

**Look for `Online as` in the log.** This line comes when the bot is connected. It also has the name of the bot and the number of its servers. Is it the bot that you mean? If the log says `in 0 servers`, [bring the bot into your server](tutorial/first-bot.md#5-bring-the-bot-into-your-server).

**Start the bot again.** A running bot does not see what you change in a file. Save the file, stop the bot with Ctrl+C, and start it.

**Let the bot tell you every step.** Make it like this:

```python
app = bot.Bot(logs="DEBUG")
```

Then do again what does not work, and watch the log. This is a `/ping` without a problem:

```text
2026-12-27 12:31:20 DEBUG   phobos.gateway   The event INTERACTION_CREATE came
2026-12-27 12:31:20 DEBUG   phobos.restful   POST /interactions/1001/***/callback: 204 after 1 ms
2026-12-27 12:31:20 DEBUG   phobos.interactions /ping took 1 ms
```

| In the log | What it tells you |
| --- | --- |
| `The event INTERACTION_CREATE came` | Somebody has used a command, a button or a form, and your bot knows it. If this line is missing, the problem is between Discord and your bot, and not in your function. |
| `The event MESSAGE_CREATE came` | The bot has got a message. It is there also when the bot may not read the text. |
| `/ping took 1 ms` | Your command has ended. If this line does not come, the command still waits for something. |
| `/ping failed` | Your command raised an error. It stands below this line. |
| `POST ...: 204 after 1 ms` | Your bot asked Discord for something. 200 and 204 mean yes. 400 and more mean no. |

## The bot does not start

### An import fails

| You see | Why, and what helps |
| --- | --- |
| `No module named 'phobos'` | Phobos is not in the Python that runs your bot. With uv, start it with `uv run bot.py` and not with `python bot.py`. With pip, use the same Python for both: `python -m pip install phobos-discord`, and then `python bot.py`. |
| `cannot import name 'bot' from` or `cannot import name 'oauth' from` | Look at the path behind it. If it is a file `phobos.py` of your own, give this file another name. If not, this version of Phobos is too old. Run `uv add "phobos-discord>=0.0.4"`, or `pip install --upgrade phobos-discord`. |
| `phobos.voice needs the package pynacl. Install Phobos with its extra` | Voice, sound files and commands over HTTP need more packages. Install `"phobos-discord[voice,audio]"` or `"phobos-discord[http]"`, with the quotes. |

### The installation fails

| You see | Why, and what helps |
| --- | --- |
| `No matching distribution found for phobos-discord` | pip belongs to a Python that is too old. Phobos needs 3.12 or newer. Look at `python --version`. |
| `does not satisfy Python>=3.12` | The same, from uv. In `pyproject.toml`, write `requires-python = ">=3.12"`. If there is a file `.python-version` with an older number, run `uv python pin 3.14`. |
| `Failed to build` or `subprocess-exited-with-error` | Have you written `phobos` and not `phobos-discord`? That is [the wrong package](#the-wrong-package). |
| `externally-managed-environment` | The Python of your system does not let pip install anything into it. Take [uv](tutorial/first-bot.md#1-install-uv), or make a place of its own for the bot with `python3 -m venv .venv` and `source .venv/bin/activate`. After that, pip works in this terminal. |
| ``No `pyproject.toml` found`` or `Failed to spawn: bot.py` | The terminal is not in the folder of your bot. Go there with `cd my-bot`. |

### The wrong package

On PyPI, `phobos` is a different project, and it has nothing to do with Discord. This one is called `phobos-discord`. Only in your code the name is `phobos`.

Phobos needs Python 3.12 or newer, and there the wrong package usually fails to install. Then nothing is left of it, so run `uv add phobos-discord` or `pip install phobos-discord`.

If the wrong one is installed, remove both with `pip uninstall phobos phobos-discord`, and then install the right one. They write into the same folder. If you remove only one, files are missing in the other, and you see errors such as `module 'phobos.models' has no attribute 'Model'`.

### The token does not work

| You see | Why, and what helps |
| --- | --- |
| `The bot has no token.` or `KeyError: 'DISCORD_TOKEN'` | This terminal does not know the token. Each new window starts without it, so [give it the token](tutorial/first-bot.md#7-start-it) again. |
| `The token is missing, or it has a space or a line break in it.` | The variable is there, but it is empty or has more in it than the token. Copy the token again, and paste nothing else. |
| `Discord closed the gateway with 4004. The token is wrong.` | It looks like a token, but Discord does not know it. Maybe somebody has pressed **Reset Token**, or there are quotes around it. [Get a new one](tutorial/first-bot.md#4-get-the-token). |

Two things often go wrong here:

- **The command is for another terminal.** `export` is for Linux and macOS, and `$env:` is for PowerShell on Windows. If you write the line for PowerShell into bash, it says `:DISCORD_TOKEN: command not found`.
- **The token is in a file `.env`.** Phobos does not read this file by itself. Start the bot with `uv run --env-file .env bot.py`.

### `Discord closed the gateway with 4014`

The whole text is this one, with the intents that you have asked for:

```text
phobos.errors.GatewayClosedError: Discord closed the gateway with 4014. The bot may not use one of these intents: MESSAGE_CONTENT. Turn it on in the developer portal, or do not ask for it.
```

You have to turn on such an intent in two places, in your code and in the portal. The second one is missing. [Turn on a privileged intent](guides/intents.md#turn-on-a-privileged-intent) shows where. Check that you have opened the right app.

### `The bot did not start.`

Phobos has looked at your program and found something that could never work. Each line below this sentence is one mistake, and it says how to repair it:

```text
phobos.errors.StartError: The bot did not start.
- welcome would never hear GuildMemberAdd. Write intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS, and turn it on in Discord's developer portal.
- /coins wants 'database', but no Database was shared. Call share(Database, ...) first.
```

| The line says | Read more |
| --- | --- |
| `would never hear` | Your function waits for an event that Discord does not send without an intent. [The table of intents](guides/intents.md#which-intent-brings-which-event) shows which one brings it. |
| `but no Database was shared` | Your function wants a [shared value](guides/shared-values.md#the-smallest-example), and nobody gave it to the bot. |
| `The bot has 3 of 1000 new sessions left for today` | Something has started your bot very often today, most likely after a crash that repeats. Stop that first, and look for the first error in the log. The line says when the bot can start again. [Why Phobos does not try](how-it-works/sessions.md#how-long-phobos-waits) |
| `What prepares the bot must be a function.` | You have called the function yourself. Write `app.run(prepare)` and not `app.run(prepare())`. If it needs a value, put `lambda:` in front. |
| `app.run() starts an event loop, but one runs already.` | [Use `await app.start()`](guides/bot.md#run-it-inside-a-program-of-your-own) inside an `async def`. If it happens while a plugin loads, the plugin imports `bot.py`, and it [must not do that](guides/plugins.md#what-the-file-must-have). |

### The error is about one command or function

Phobos looks at each function when Python reaches it. So these errors come before the bot connects, and most of them start with the name of the function:

| You see | What to write |
| --- | --- |
| `ping: it has no description.` | One sentence in `"""` as the first line of the function. |
| `command needs brackets.` | `@app.command()` and not `@app.command`. |
| `ping: it needs a first parameter for what Phobos passes in.` | `context: bot.Context` as the first parameter. |
| `ping: write it with async def, so it can wait.` | `async def` and not `def`. |
| `roll: 'sides' has no type.` | The type behind the name, such as `sides: int`. |
| `film: 'Film Night' cannot be a name in Discord.` | A name with small letters and without spaces, such as `film-night`. |
| `ping2: /ping is taken by ping.` | Another name for one of the two commands. |
| `welcome: the type of the first parameter must be one event class.` | The event, such as `event: events.MessageCreate`. |

There are more of them in the guides about [commands](guides/commands.md#what-goes-wrong) and [events](guides/events.md#what-goes-wrong). If the error names a file such as `bot.toml`, look at [Settings](guides/settings.md#what-goes-wrong). If the bot starts on your computer but not on your server, look at [Keep it running](tutorial/running-it.md#what-goes-wrong).

### It starts, and then nothing happens

| In the log | Why, and what helps |
| --- | --- |
| `This bot has nothing to do.` | Your functions stand below `app.run()`, so Python has not reached them. `app.run()` must be the last line. If they are in plugins, [load the plugins](guides/plugins.md#three-ways-to-load). |
| `Could not connect to Discord. ClientConnectorDNSError` | The computer has no internet, or it cannot find Discord. Phobos goes on trying, so repair the network and wait. |
| nothing at all | [The log is empty](guides/errors-and-logging.md#the-log-is-empty) has the two usual reasons. |

## A slash command does not work

### The command is not in the list

Go through this from the top:

1. **Did the bot upload it?** The log says `Uploaded 3 commands`. If the number is too small, or this line is missing, the command stands below `app.run()`, or its plugin is not loaded. If the log says `The commands were not uploaded`, the last line below it has the reason.
2. **Load Discord again.** The app keeps a copy of the list. On a computer, press Ctrl+R, or Cmd+R on a Mac. On a phone, close the app and open it again.
3. **Is it the right bot, and is it in this server?** The token belongs to one app. Compare the name behind `Online as` with the one in the list of members. If the bot is not there, open its install link again. The link needs the scope `applications.commands`. Discord adds it by itself when the link has the scope `bot`.
4. **Is the command only for some places?** A command that you have uploaded [for one server](guides/commands.md#when-discord-gets-your-commands) is only there, and never in direct messages. With [`guild_only` or `needs`](guides/commands.md#who-may-use-it), nobody sees it in direct messages. And with `needs`, only people with the permission see it.
5. **Do you see commands of other bots in this channel?** If not, you may not use any here. You need the permission **Use Application Commands**. If only your bot is missing, look at **Server Settings**, **Integrations**. Somebody can turn off a command there.

Is a command in the list twice? Then it was uploaded once for this server and once for all. [Commands](guides/commands.md#when-discord-gets-your-commands) says how to take one away.

### Discord says that the application did not respond

Discord waits three seconds for the first answer. After two, Phobos asks for more time by itself. So a slow command alone is not the reason, as long as it waits with `await`. Look into the log:

| In the log | Why, and what helps |
| --- | --- |
| nothing new, because the program has ended | Start the bot. Discord shows the commands also when it is off. |
| nothing new, although the bot is online | With `logs="DEBUG"`, there is no `The event INTERACTION_CREATE came`. Open your app in the Developer Portal, on the page **General Information**. The field **Interactions Endpoint URL** must be empty, or Discord sends all commands to that address. |
| `404, code 10062. Unknown interaction.` | The answer came too late, because [something has blocked the bot](#something-blocks-the-bot). |

### The bot answers something else

These sentences come from Phobos:

| The person reads | Why, and what helps |
| --- | --- |
| `Done.` | Your command has ended without an answer. Most of the time, the `await` in front of `context.respond(...)` is missing. Then the terminal says `coroutine 'Context.respond' was never awaited`. |
| `Something went wrong.` | Your code raised an error. The log has a line such as `/ping failed`, and the error below it. |
| `I am not allowed to do this. I need a permission or a higher role.` | Discord has refused the bot, and not the person. The log says which call it was. [`403, code 50013`](#the-bot-lacks-a-permission) shows what to do. |
| `This command has changed. Try again in a few minutes.` | Discord shows an old form of the command. Load Discord again. If it stays, look if the last upload has failed, or if [an older bot still runs](#the-bot-runs-twice). |
| `This only works in a server.` | Somebody has used the command in a direct message, and it needs a server. |
| `You need these permissions: Ban Members.` | [A check](guides/permissions-and-checks.md#ask-for-a-permission) has said no. It is about the person, and not about the bot. |
| `This is not for you.` | The command has the check [`hooks.OnlyFor`](guides/permissions-and-checks.md#ready-checks), and the ID in it is not the one of this person. For a button, `only_for=` names another person. |
| `You may not use this.` | A check of your own has returned `False`, or an `await` is missing in it. The log names it. |
| `Try again in 60 seconds.` | The command has [a cooldown](guides/permissions-and-checks.md#not-too-often). |

Does an option with suggestions show none? Then your function for them has probably failed. The log says `The suggestions of /ask failed`, and the error stands below it.

### The bot runs twice

Maybe an old program still runs, for example on a server. Then both hear everything, and a chat command gets two answers. From a slash command, Discord takes only the first answer. The slower program has this at the end of its error: `400, code 40060. Interaction has already been acknowledged.`

[Stop one of them](how-it-works/sessions.md#the-bot-answers-everything-twice). If you cannot find the old one, a new token helps, because the old program cannot use it.

## A chat command does not answer

Write `@YourBot ping` in place of `!ping`, with a real mention of the bot. A mention of its role, which often has the same name, does not count.

- **The mention works.** Then the bot most likely cannot read the other messages. The log has said so at the start: `Without the intent MESSAGE_CONTENT, a command with the prefix works only in direct messages.` [Turn the intent on](guides/intents.md#turn-on-a-privileged-intent), or let people always mention the bot. If this line is not in the log, compare the prefix in `bot.Bot(...)` with the one that you write.
- **The mention does not work either.** Look for `prefix=` in `bot.Bot(...)`. Without it, there are no chat commands at all, also not with a mention. If it is there, look at the name of the command, because the bot says nothing about a name that it does not know.

If the bot answers with `must be a channel of this server that you can see`, [Chat commands](guides/chat-commands.md#where-must-be-a-channel-of-this-server-that-you-can-see) has the reasons.

A chat command that forgets to answer stays silent too. There is no `Done.` in chat, and no warning in the log. The other cases are in [Nothing happens after `!roll`](guides/chat-commands.md#nothing-happens-after-roll).

If you read the messages yourself, with `@app.listen()` and `event.content`, the reason is the same. [The text is empty](guides/events.md#the-text-of-a-message-is-empty) without this intent.

## A button, a menu or a form does not work

| What you see | Why, and what helps |
| --- | --- |
| The log says `Someone used the button or the form 'hello', but this registry does not have it.` | The bot has no button with this name now. A class needs `app.add_component(Hello())`. If you have renamed it, old messages still have the old name. If it is in a plugin, the plugin must be loaded. |
| The log says `Someone used a button or a form that is not from Phobos.` | The message is from an older program, or you have written the `custom_id` yourself. Send the message again, with a button that Phobos has made. |
| The person reads `This button is out of date.` | You have changed what the button carries, and this message is older than that. [Buttons, menus and forms](guides/components.md#a-button-that-remembers) shows what a button carries. Send the message again. |
| The person reads `Something went wrong.` | Your function raised an error. The log says `The button 'hello' failed`. |
| The log says `A form must be the first answer, and there is one already.` | Your code has answered before, or it worked for more than two seconds. Open the form first, and do the slow work when it comes back. |
| Nothing happens, and there is no error | Look for `The button 'hello' took 1 ms` with `logs="DEBUG"`. If it is there, your function has run, but it gave no answer. After a click, Phobos sends no `Done.` and writes no warning. If it is not there, go through [the list for commands](#discord-says-that-the-application-did-not-respond). |

A restart alone is not the reason. Buttons and forms of Phobos carry their data in the message, so they work after it too. Only what your own code keeps in a variable is gone.

## Members are missing

Discord does not tell a bot who joins, leaves or changes, unless the bot asks for it. That needs the intent `GUILD_MEMBERS`, [in the portal and in your code](guides/intents.md#turn-on-a-privileged-intent).

| What you see | Why, and what helps |
| --- | --- |
| The bot does not start, because a function `would never hear GuildMemberAdd` | The intent is missing in your code. |
| `guild.fetch_members()` is refused | The intent is not turned on in the portal. For this call, Discord looks only there. |
| The log says `hears GuildMemberUpdate only for the bot itself` | The intent is missing here too. The bot starts anyway, because the event can still come for the bot. |
| `context.member` is `None` | The command was used in a direct message. There are no members, so take `context.user`. |
| `NotCachedError: This cache does not keep that.` | The cache remembers members only if you ask for it. The end of the error says what to write. |
| The cache has only a few members | Discord sends the others only if the bot [asks for them](guides/cache.md#the-people-of-a-server). It does that with `bot.Bot(cache=...)`, and in many servers it takes some minutes. |
| You do not know who is online | This is another intent, `GUILD_PRESENCES`. [See who is online](guides/intents.md#see-who-is-online) has a way without it. |

## Discord says no

When Discord refuses a call, the error starts with the call itself. Then come the number, and Discord's reason:

```text
phobos.errors.ForbiddenError: POST /channels/1100000000000000000/messages: 403, code 50013. Missing Permissions. Give the bot the permission that this needs. If this is about a member or a role, the highest role of the bot must also stand above them.
```

Here the bot wanted to write a message into a channel. These numbers come most often:

| The line says | Why, and what helps |
| --- | --- |
| `403, code 50001. Missing Access` | Most of the time, the bot cannot see this channel. Give its role the permission **View Channel** there. |
| `403, code 50013. Missing Permissions` | The bot sees it, but it may not do this. Look at [the permissions and the order of the roles](#the-bot-lacks-a-permission). |
| `403, code 50007. Cannot send messages to this user` | This person takes no messages from your bot. No permission helps here. Catch the [`errors.ForbiddenError`][phobos.errors.ForbiddenError]. |
| `404, code 10003. Unknown Channel` | The ID is wrong, or the channel is gone. Maybe you have copied the ID of the server or of a message. |
| `401. Unauthorized` | The token is wrong, or it has stopped working while the bot was running. Get a new one, and start the bot again. |
| `401, code 50027. Invalid Webhook Token` | Your command has answered later than [15 minutes](how-it-works/interactions.md#the-token-and-its-15-minutes) after its start. Send a normal message with `app.rest.send_message(...)`. |
| `This is Discord's fault, so it may work again later.` | The number is 500 or more, and your code is fine. Wait a few minutes. If the call makes something new, [look first](how-it-works/rest.md#this-is-discords-fault) if it is there already. |
| `the connection to Discord failed` | There is no number, because no answer came. Look at the internet of the computer, and at its firewall. |

### The bot lacks a permission

The bot gets no permissions from the person who uses the command. It has a role of its own, and that role needs them. This command shows what the bot may do in a channel:

```python
@app.command(ephemeral=True)
async def rights(context: bot.Context) -> None:
    """Show what I may do in this channel."""
    mine = await context.fetch_own_permissions()
    await context.respond(", ".join(mine.titles()) or "Nothing.")
```

Use it in the channel where it does not work, because a channel can make [exceptions](how-it-works/ids-and-permissions.md#who-may-do-what). The names are those that you see in Discord.

Is the permission missing in the answer? In Discord, open **Server Settings** and **Roles**, choose the role of your bot, and turn it on. If it is on there, look at the permissions of the channel.

Is the permission there, and Discord still says 50013? Then it is the order of the roles. In the list under **Roles**, the highest role of the bot must stand above the role that it gives, and above the highest role of the person that it bans, kicks or renames. Pull the role of the bot up. [When the order of the roles counts](how-it-works/ids-and-permissions.md#when-the-order-of-the-roles-counts) has the exact rules.

## A message is refused

Phobos counts before it sends. If something does not fit, nothing goes out, and the error starts with `Discord would refuse this message.` The rest of it names every problem:

| The rest says | Why, and what helps |
| --- | --- |
| `content: 2001 characters, the limit is 2000` | The text is too long. Make it shorter, or cut it into several messages with [`markdown.split`][phobos.markdown.split]. You can also send it as [a file](guides/layouts.md#files-and-pictures), or show it in [pages to turn](guides/components.md#pages-to-turn). |
| `it is empty, so give it some content` | There is no text in it, or only spaces. Print the variable that you send. |
| `parts: 45, the limit is 40` | A layout has too many parts. Show fewer things at once. |

[Phobos counts for you](guides/layouts.md#phobos-counts-for-you) has the other limits.

Phobos does not see every mistake. What only Discord notices comes back as an error from there, and it names the place:

```text
phobos.errors.HTTPError: POST /channels/1100000000000000000/messages: 400, code 50035. Invalid Form Body: embeds.0.fields.1.value: This field is required.
```

Discord counts from 0. So `embeds.0.fields.1.value` is the value of the second field in the first embed.

Did the message arrive, but nobody got a ping? That is no error. With Phobos, a message pings people, but no roles and not `@everyone`. [Whom a message pings](guides/layouts.md#whom-a-message-pings) shows how to allow them.

## A plugin does not load

Most errors start with the file or the plugin that has the problem:

| You see | Why, and what helps |
| --- | --- |
| `Nothing in features was loaded.` | At least one file in the folder is broken, and then Phobos loads none of them. The rest of the line names each broken file and what is wrong with it. |
| `features.helpers: There is no plugin in this file.` | The file only helps the others. Start its name with an underscore, as in `_helpers.py`. If it should be a plugin, it needs the variable `plugin` or the function `create`. |
| `feature: There is no such file.` | The name of the folder is wrong. Compare it with the one beside `bot.py`. |
| `No plugin with the name 'dicee' is loaded. Did you mean dice?` | `reload` and `unload` want the name of the plugin, not of its file. |
| `The old version still runs.` | The new code has a mistake, and the beginning of the line says which one. Repair it, and reload again. |

A reload reads only the plugin itself. If your change is in `bot.py`, or in another file that the plugin imports, start the bot again. [Plugins](guides/plugins.md#change-the-code-while-the-bot-runs) says what else a reload cannot do.

## Voice does not work

| What you see | What helps |
| --- | --- |
| `phobos.voice needs the package pynacl.` | [Install the two extras](guides/voice.md#what-you-need) |
| `VoiceClosedError: The call is over.` | The rest of the line has the reason. [When a call ends](guides/voice.md#when-a-call-ends) says what to do about each one |
| `Discord did not let the bot into the channel 2 within 10 seconds` | [The bot does not come](guides/voice.md#the-bot-does-not-come) |
| `Nobody else was in the channel, so there was nobody to share the keys with.` | Join the voice channel first, and then use the command |
| `The bot is in a call of the server 1100000000000000000 already` | Discord allows one call for each server. [Use a queue](guides/voice.md#songs-one-after-the-other) |
| It is in the channel, but it is silent | [Nobody hears anything](guides/voice.md#the-bot-joins-but-nobody-hears-anything) |
| The log says `This call has no end-to-end encryption.` | Phobos sends no sound then. This can happen in a stage channel. See [What it cannot do](guides/voice.md#what-it-cannot-do) |
| The sound has holes, and the log says `The sound was 1.5 seconds late` | [The sound stutters](guides/voice.md#the-sound-stutters) |
| `Discord did not answer over UDP. A firewall may block it.` | [Allow UDP, or try another network](how-it-works/voice/joining.md#discord-did-not-answer-over-udp-a-firewall-may-block-it) |

## The bot is slow or loses its connection

### Something blocks the bot

A bot does many things at the same time, but only while each of them waits with `await`. One `time.sleep(10)`, a long calculation or a library such as `requests` stops all of it. These signs belong together:

- All commands are slow at the same moment, also the simple ones.
- People read that the application did not respond, and the log says `404, code 10062. Unknown interaction.`
- The log says `Lost the connection` again and again.

Python can tell you what it is. Start the bot in its development mode:

=== "uv"

    ```bash
    uv run python -X dev bot.py
    ```

=== "pip"

    ```bash
    python -X dev bot.py
    ```

Now there is a warning each time when something holds up the bot for longer than a tenth of a second. It is a long line. Look at the name and at the end:

```text
2026-12-27 12:41:30 WARNING asyncio          Executing <Task finished name='count' ...> took 0.600 seconds
```

Here it is the function `count`, which hears an event. For a timer, the name is that of the timer. For slash commands, clicks and chat commands, you see only `CommandRegistry.handle`, `ComponentRegistry.handle` or `ChatReader.handle`. Then add `logs="DEBUG"`, and one of the next lines has the name of the command, such as `/draw took 1002 ms`.

Write `await asyncio.sleep(10)` in place of `time.sleep(10)`. Put everything else that is slow into a thread, with `await asyncio.to_thread(...)`. [Sessions](how-it-works/sessions.md#lost-the-connection-again-and-again) has an example.

### Only some calls are slow

Discord allows only a certain number of calls in a time, and Phobos waits when it is reached. The log says so, for example `POST /channels/2/messages waits 4.2 s for its limit.` Nothing is lost, and other commands go on. If it happens often, your bot needs fewer calls: one message with ten lines, and not ten messages. [What Phobos waits for](how-it-works/rest.md#what-phobos-waits-for) explains the limits.

### The connection breaks

A line such as `Lost the connection.` is normal a few times a day. Phobos comes back by itself, and the log says `The connection is back. Nothing was missed`. If it says `The connection is back, in a new session`, the bot has missed what happened in between. If it happens every few minutes, look [for something that blocks](#something-blocks-the-bot), and then at the internet of the computer. [Sessions and lost connections](how-it-works/sessions.md#what-goes-wrong) explains the reasons that stand in the line.

## A timer did not run

| What you see | Why, and what helps |
| --- | --- |
| The log says `The timer report failed` | It did run, and your code raised an error. The error stands below the line. The timer runs again the next time. |
| `every` never runs | It waits for one whole interval first, and it starts to count again after each restart. For once a day, take `daily`. |
| `daily` has left out a day | The bot was off at that time. It does not catch up. |
| `daily` runs at the wrong hour | Look at the time zone. With `tzinfo=datetime.UTC`, nine is not nine o'clock in your city. See [Every day at nine](guides/timers.md#every-day-at-nine). |
| `ZoneInfoNotFoundError` | Python has no list of time zones, as on Windows. Install the package `tzdata`. If you have it, look for a typing mistake in the name. |
| Nothing, and no error | [The timer never runs](guides/timers.md#the-timer-never-runs) has a list. |

## Ask for help

You do not have to find it alone. With these four things, others can help you quickly:

1. What you did, what you expected, and what happened.
2. The whole error, from the first line to the last, as text and not as a picture.
3. The line of the log with the versions, such as `Phobos 0.0.4 on Python 3.14.6`. It comes right after the start.
4. The smallest program that still shows the problem. While you make it smaller, you often find the reason yourself.

The log of Phobos holds no token and no text of messages, so you can show it. But look at everything else before you post it:

- **The token** can stand in your code, in a file `.env`, and in the terminal. PowerShell shows it when you paste it.
- **The URL of a webhook** is a secret as well. Everybody who has it can write into the channel.
- **A website with a login** has more secrets: the client secret, the key for the cookies, and the tokens of people.
- **Your own `print` and your own errors** can show things that people have written.

Has somebody seen the token? Press **Reset Token** first, and ask your question after that. [Security](guides/security.md#the-token) says more.

--8<-- "help.md"

If you think that the mistake is in Phobos, open [an issue on GitHub](https://github.com/artyyykiwi/phobos/issues). Could somebody use it to do harm? Then do not write it there, but [report it in private](contributing.md#report-a-security-problem).
