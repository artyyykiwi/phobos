# Changelog

What is new in each version.

From 0.0.4 on, no public name goes away without a warning. If a name has to go, Phobos says so for one version first, and it still works in that time. What changes in other ways stands under "Look at your program".

## 0.0.5

This is the first stable version. No name from 0.0.4 was removed or changed.

**Look at your program**

- **A bot asks Discord before it starts how many new sessions are left for today.** If fewer than ten would remain, it does not start, and an `errors.StartError` says when it can. Discord resets the token of a bot that uses all of them, and a program that crashes and starts again all the time can do that in one night. If Discord does not answer, the bot starts as before.
- If your own tests count the calls to a Discord of their own, there is one more at the start: `GET /gateway/bot`.

**New**

- `app.join_call(channel, follow=True)` and [`voice.join`][phobos.voice.join] with `follow=True` go along [when somebody moves the bot](guides/voice.md#when-somebody-moves-the-bot). The song goes on in the other channel, and also when Discord changes the voice server. Without it, a move still ends the call.
- [`VoiceClient.channel_id`][phobos.voice.VoiceClient.channel_id] says where the call is. With `follow=True` and [`VoiceClient.move`][phobos.voice.VoiceClient.move], a call without `voice.join` can move too.
- The log warns when a bot has only a few new sessions left.
- A private way to [report a security problem](contributing.md#report-a-security-problem).

**Tried for the first time**

- The real Discord: messages with embeds, files, buttons, layouts and polls, threads, roles, invites, emojis and webhooks. Discord takes every kind of command. A bot joins a voice channel, and goes along when it is moved.

## 0.0.4

This version makes bots shorter to write. No name from 0.0.3 was removed or changed.

**Update soon if one of these fits your bot**

- **A sound file could open other files.** [`audio.open_file`][phobos.audio.open_file] with a path also followed playlists. So if a bot saved a file from a person and played it, that file could play other sounds from the computer of the bot. Now it opens only the file that you name, and playlists such as `.m3u8` no longer play.
- **Phobos did not read some guards, and said nothing.** With `permissions = ...`, `cooldown = hooks.Cooldown(...)` or `owner_only = True` in the class of a command, everybody could use it. Now this is an error that says what to write, also for groups, buttons, menus, pages and forms. If such a name is for your own code, begin it with an underscore.

**Look at your program**

- **A check that returns `False` now refuses the person.** Before, it let everybody in. Everything that counts as false refuses, such as `0` or an empty list, and the person reads "You may not use this." Only `None` lets people in, because a check without `return` gives that. So look out for `return context.member and ...`, which is `None` in a direct message.
- A check that forgets an `await` also refuses, and the log says so. Before, it let everybody in.
- **Two objects for the same person are equal now**, also a `Member` and a `User`. So `old != new` no longer shows that something about a member has changed. Compare the fields, such as `old.roles != new.roles`. And in a `dict` or a `set`, a person is there once for all servers. For one server, use `(guild_id, user.id)` as the key.
- An object in a text is now its mention: `f"Hello, {user}!"` pings the person, and `f"{channel}"` is a link to the channel. Before, the text showed the whole object. A server gives its name. `repr` still shows everything, but no longer the email address of a user.
- Permissions have the words of Discord's app now, such as "Manage Server" and "Timeout Members". If you compare such a text in a test, change it.
- An ID has to be a number everywhere. A text such as `"123"` in a list of IDs worked before, and now the error says to write `int(...)`.
- A menu in which nobody picked anything gives an empty list and no longer an empty tuple. Write `if not values`.
- A plugin with a method that has the name of an event, such as `async def on_message`, but no `@listeners.listen()`, does not load any more.
- The timers of a plugin start only after the bot has passed its check.
- In a [chat command](guides/chat-commands.md), people who may not use a group or a command no longer read what is in it or how to write it.

These were mistakes before, but nobody told you. Now they are errors that say what to write, most of them before the bot starts:

- Names that Phobos does not read in the class of a command, a group, a button, a menu, pages, a form or a plugin, such as `default_member_permissions`, `custom_id`, `guild_only` in a plugin or `only_for`.
- A type in the place of an option, such as `who = models.Member`, and a limit in `Annotated` that is no option, such as `range(1, 101)`.
- `hooks.Needs([...])` with a list, `None` for a setting of a group, and `Mentions(everyone="no")`, which pinged everybody.
- Pictures of an embed without `https://`, `http://` or `attachment://`, colors above `0xFFFFFF`, and a file that is not made of bytes.
- A sound of your own that is not made of Opus frames of 20 ms. Before, people heard noise or nothing.

**Look at your own classes**

- Phobos now reads `needs`, `guild_only` and `nsfw` in a command, and `needs` in a button or a form. An option or an attribute with this name needs another one.
- An attribute of yours with the name of something new, such as `message`, `delete`, `stop`, `group` or `check`, replaces the new one in your class.
- If your own class extends `layouts.Embed`, `Field`, `File`, `Message` or `Poll` and adds fields, it needs `kw_only=True`.
- Your own [`models.ModelCalls`][phobos.models.ModelCalls] needs `download` and `get_user_voice_state`. Your own [`chat.ChatCalls`][phobos.chat.ChatCalls] needs `get_user` and `get_guild_role`. Your own [`interactions.AnswerCalls`][phobos.interactions.AnswerCalls] needs `get_answer` before `Answer.fetch_message` works.
- A `models.GuildJoinRequest` is no `models.Unique` any more, because its `created_at` can be missing.
- For a damaged file, `audio.open_file` raises only a `ValueError`, and no error of PyAV.
- Type checkers want new parameters in a class that replaces `RESTClient.send` or `send_message`. And `embed.footer` and `embed.author` can be a text now.

**Easier to write**

- `bot.Bot()` takes the token from the environment variable `DISCORD_TOKEN` by itself. And [`bot.Context`][phobos.interactions.Context] is the context, so one import fewer.
- Everything that sends takes the parts of a message directly: `await context.respond(card)`, `await channel.send("The map", files=[file])`, `await message.reply(embeds=[card], components=[yes, no])`. Buttons need no row around them.
- Commands can take whole objects: `who: models.User`, `role: models.Role`, `place: models.Channel` and `how_long: datetime.timedelta`, for which people write `10m` or `2 days`.
- `needs=permissions.Permissions.BAN_MEMBERS` hides a command from people who may not use it, and refuses them too. `guild_only=True` and `nsfw=True` do the same for places. All three also work for a whole [group](guides/commands.md), which `app.group(...)` makes.
- Suggestions stand beside their command: `@play.suggests("song")`.
- Buttons and forms need no state, and [`components.menu`][phobos.components.menu] makes a menu out of a function. `only_for=user` keeps everybody else away from a button.
- `who == context.user`, `role in member.roles` and `event.emoji == "👍"` do what they say. Before, they were always false.
- `context.respond` returns the [answer][phobos.interactions.Answer], so you can `edit` and `delete` it.
- `@app.every(minutes=5, now=True)`, `presence=gateway.playing("chess")`, `member.has_role(role)`, `models.find(roles, name="Helper")`.

**New**

- [`Bot.join_call`][phobos.bot.Bot.join_call] joins a voice channel in one line, and [`voice.Player`][phobos.voice.Player] is the queue for it. Sounds can pause, and their volume can change while they play.
- [`bot.Bot(cache=...)`][phobos.bot.Bot] feeds the [cache](guides/cache.md) and loads the members by itself. [`Cache.before`][phobos.cache.Cache.before] gives what was there before an edit or a delete, and `voice_states=True` remembers who is in which call.
- [`bot.Started`][phobos.bot.Started] comes once, when the bot knows all its servers. [`Bot.stop`][phobos.bot.Bot.stop] ends the bot calmly, [`Bot.spawn`][phobos.bot.Bot.spawn] starts a job that ends with it, and [`Bot.check`][phobos.bot.Bot.check] finds mistakes in a test, without a connection.
- `app.wait_for(events.MessageCreate, author=user, seconds=60)` waits for one event, and `app.stream(...)` for many. `app.latency` and `app.is_connected` say how the connection is.
- Ready checks: [`hooks.HasRole`][phobos.hooks.HasRole], [`hooks.OnlyFor`][phobos.hooks.OnlyFor], and [`hooks.BotNeeds`][phobos.hooks.BotNeeds] for what the bot itself needs. [`Context.check_rank`][phobos.interactions.Context.check_rank] refuses a moderator who wants to act on somebody above them, and [`Guild.outranks`][phobos.models.Guild.outranks] compares any two members.
- [`phobos.markdown`](reference/markdown.md) writes times, links and code, splits long texts, and [`markdown.escape`][phobos.markdown.escape] makes a text from people harmless.
- [`Channel.purge`][phobos.models.Channel.purge], [`Channel.change_permissions`][phobos.models.Channel.change_permissions], `async with channel.typing():`, and `read` and `save` for files and emojis.
- [`components.StatefulPages`][phobos.components.StatefulPages] are pages about something, such as a search. A form can be filled in already with `build(filled=...)`.
- Messages can be `silent=True` or have `previews=False`, and a file can be a `spoiler`.
- A [webhook](guides/webhooks.md) can send under another name and picture for each message.
- [`testing.click`][phobos.testing.click], [`testing.pick`][phobos.testing.pick] and [`testing.submit`][phobos.testing.submit] use a button, a menu or a form in a test, with all its checks.
- [Timers](guides/timers.md) can ask for [shared values](guides/shared-values.md), as commands and listeners do.
- The log says when messages come without their text, because the bot has no intent `MESSAGE_CONTENT`. `app.wait_for` refuses an event that never comes with the intents of the bot.
- [`testing.FakeContext`][phobos.testing.FakeContext] has roles, ranks and permissions of the bot, so you can test who may do what.
- Pages for people who come [from discord.js](coming-from-discordjs.md) or [from JDA](coming-from-jda.md), and a guide for [moderation](guides/moderation.md).

**Repaired**

- If Discord does not let the bot do something, the person who asked reads that the bot needs a permission or a higher role, and not only "Something went wrong."
- Permissions are sent as text, as Discord wants it, and no longer as numbers.
- Many errors now say what to write, also for the words of other libraries, such as `ephemeral=True` or `permissions=`.
- An edit that brings an embed shows it, also if the message had `previews=False`. And a message with a sticker can become a [layout](guides/layouts.md).
- After a private answer that got lost, `context.update` never writes into a public one.
- `emoji` and `channel_types` in the class of a button or a menu work. They were ignored.
- `channel.delete_messages` takes any number of messages, also only one.
- A reason longer than 512 characters is cut, and no longer refused by Discord.
- A bot that stops during a song ends at once.
- A voice join and a new presence never wait behind many questions for members.
- `audio.open_file` and `VoiceClient.play` say what is wrong with something that is no sound. Before, the others heard nothing.
- A new sticker is sent with the type of its picture. Without it, Discord is said to refuse it.
- If the bot leaves a voice channel while its line to Discord is dead, it says so again on the next line. Before, it stayed in the channel.
- A bot that is stopped twice, for example with Ctrl+C, still unloads its plugins.
- Errors in the log no longer show a message or a text that somebody entered.
- A quiet bot no longer keeps the last event in its memory, for example the text of a deleted message.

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
