# Changelog

What is new in each version. Phobos is young, so a new version can also change names. If one does, it stands here.

## 0.0.3

No name from 0.0.2 was removed or changed. But Phobos now refuses some mistakes that it did not see before, so look at the first list.

**Look at your program**

- **`checks` in the class of a [`commands.Group`][phobos.commands.Group] did nothing, and everybody could use the commands.** Now they count, and so do `hooks`. If you have such a class, update soon. In a class of [`bot.Bot`][phobos.bot.Bot], they still do not work, but now an error says so.
- In a [chat command](guides/chat-commands.md), people can only name a channel of the same server that they can see themselves. Before, somebody could write the number of any channel that the bot knows, and the bot used it.
- A group refuses what it would ignore: `ephemeral`, `slash`, `chat`, `aliases` and `on_error`. And a command inside a group refuses what Discord knows only for the whole group, such as `default_member_permissions`.
- Phobos counts more before it sends a [layout](guides/layouts.md): what is in a `models.Collapsible`, a text or a list in the place of a part, and a section with nothing beside it.
- In a [test](guides/testing.md), a message that is empty or too long now fails also with `user.send`, `channel.send` and `message.edit`. `testing.run` and `testing.say` raise a `CommandError` for a mistake in the command, and a `NotSharedError` only if a shared value is missing.
- If you have written your own [`chat.ChatCalls`][phobos.chat.ChatCalls], it needs a method `get_channel`.

**New**

- [**Log in with Discord**](guides/login.md). [`oauth.WebLogin`][phobos.oauth.WebLogin] is the login for a website, with any web framework and without a database. It guards against forged logins, planted cookies and false addresses by itself.
- [Calls for a person](guides/people.md): their servers, their accounts, linked roles, and joining a server. [`oauth.OAuthClient`][phobos.oauth.OAuthClient] renews the token in time and saves it where you want it.
- [`oauth.authorize_url`][phobos.oauth.authorize_url] writes the link that invites your bot.
- [`restful.WebhookClient`][phobos.restful.WebhookClient] takes the `url` of a `models.Webhook` as it is.
- [The tutorial](tutorial/commands.md) goes on after the first bot, up to a server that keeps it running. And there is a guide for each part, from [commands](guides/commands.md) to [voice](guides/voice.md).
- Pages for people who come [from discord.py](coming-from-discordpy.md) or [from hikari](coming-from-hikari.md), and one for the moment [when something does not work](troubleshooting.md).
- [`audio.open_file`][phobos.audio.open_file] has a `bitrate`, so you choose the quality of the sound.
- [`VoiceClient.privacy_code`][phobos.voice.VoiceClient.privacy_code] is the number that people in a call can compare, to be sure that nobody listens in between.
- [`voice.Packet`][phobos.voice.Packet] has a `number` and a `moment`, so you see what got lost on the way.
- The log says when the others heard a hole in the sound, and when a call has no end-to-end encryption.
- [`hooks.Tracker`][phobos.hooks.Tracker] hears about each use of a command or a button, from the beginning to the last answer.

**Repaired**

- A sound file with only one channel plays at its full loudness. Before, it was too quiet.
- Ctrl+C and SIGTERM always end the bot, also while a timeout in your `prepare` function ends. The same is true for a job that a plugin has started.
- When a plugin unloads, its error functions and suggestions may finish before its files and databases close.
- An app with an activity can upload its commands. The command that opens the activity stays.
- The gateway and voice do not follow a redirect to another server, so the token cannot go there. And tools that show the variables of a failed function do not see the token in more places.
- An error or a log line about a `functools.partial` shows only the name of the function inside. Before, it also showed the values, and one can be the password of your database.
- One client can work in several calls of `asyncio.run`, also when it has to wait for a limit.
- Shards wait a quarter of a second longer between their starts, so a small delay on the way does not make Discord refuse one.
- A command in a group keeps its names in other languages, and the longest one counts for the size.
- A menu with choices from `build` works with `min_values` of 2 or more, and inside a `models.Collapsible`.
- At its end, the bot waits for every timer to clean up, also for one that has just been removed.
- If a [shared value](guides/shared-values.md) cannot open, you see the real error. And if a table in the [settings](guides/settings.md) does not say which class it is for, the error says only that.
- `commands.member` without its brackets is an error, as it is with all other options.

## 0.0.2

Nothing from 0.0.1 was removed, so your program keeps working.

**New**

- [`bot.Bot`][phobos.bot.Bot] puts all parts together. A whole bot is about ten lines, and `app.run()` starts it, uploads its commands and ends it properly.
- Objects from Discord can act: `await guild.create_role(name="Pilots")`, `await message.reply("Hi")`, `await member.ban()`.
- [Plugins](reference/plugins.md) load, unload and reload while the bot runs.
- [`settings.load`][phobos.settings.load] reads a TOML file into a class of your own.
- [`phobos.testing`](reference/testing.md) runs your commands in a test, without Discord and without a token.
- A bot shows a readable [log](reference/logs.md) in the terminal, and a small moon when it starts. The log never holds your token or what people write.
- Every event of the gateway has a class, and every REST call that a bot can make has a method.
- [`endpoint.WebhookEventEndpoint`][phobos.endpoint.WebhookEventEndpoint] hears over HTTP who adds your app and who buys something.
- [`commands.member`][phobos.commands.member] asks for a person and gives you the member of the server.
- This website.

**Tried for the first time**

- The real Discord: a bot logs in, stays connected, and comes back after a lost connection without missing anything.

## 0.0.1

The first version: the gateway, sharding, REST calls, commands, chat commands, buttons, menus, forms, timers, the cache, HTTP interactions and voice, each as a part that also works alone.
