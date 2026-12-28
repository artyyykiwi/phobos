# Coming from discord.py

This page is for people who have written a bot with discord.py. It shows the same bot in both libraries, says what each thing is called in Phobos, and warns you about the differences that you do not see at once.

--8<-- "state.md"

discord.py is older, and it can do some things that Phobos cannot. Read [what is missing](#what-phobos-does-not-have) before you move a bot that people need. All names of discord.py on this page are from version 2.7.1.

## The same bot twice

This bot answers `/roll`, and it reacts to every message that has the word "dice" in it:

=== "discord.py"

    <!-- unchecked: This is discord.py. -->

    ```python title="bot.py"
    import os
    import random

    import discord
    from discord import app_commands
    from discord.ext import commands


    class DiceBot(commands.Bot):
        async def setup_hook(self) -> None:
            await self.tree.sync()


    intents = discord.Intents.default()
    intents.message_content = True
    bot = DiceBot(command_prefix="!", intents=intents)


    @bot.tree.command()
    @app_commands.describe(sides="How many sides")
    async def roll(
        interaction: discord.Interaction,
        sides: app_commands.Range[int, 2, 100] = 6,
    ) -> None:
        """Roll a die."""
        await interaction.response.send_message(
            f"You rolled {random.randint(1, sides)}."
        )


    @bot.listen()
    async def on_message(message: discord.Message) -> None:
        if not message.author.bot and "dice" in message.content:
            await message.add_reaction("\N{GAME DIE}")


    bot.run(os.environ["DISCORD_TOKEN"])
    ```

=== "Phobos"

    ```python title="bot.py"
    import random
    from typing import Annotated

    from phobos import bot
    from phobos import commands
    from phobos import events
    from phobos import intents

    app = bot.Bot(intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT)


    @app.command()
    async def roll(
        context: bot.Context,
        sides: Annotated[
            int, commands.integer("How many sides", min_value=2, max_value=100)
        ] = 6,
    ) -> None:
        """Roll a die."""
        await context.respond(f"You rolled {random.randint(1, sides)}.")


    @app.listen()
    async def notice(event: events.MessageCreate) -> None:
        if not event.author.bot and "dice" in event.content:
            await event.react("\N{GAME DIE}")


    app.run()
    ```

Five things are different:

- **There is no token in the program.** `bot.Bot()` reads it from `DISCORD_TOKEN`.
- **There is no `sync`.** Phobos uploads the commands by itself.
- **The type says which event it is.** The function can have any name.
- **There is one way to answer**, `context.respond`, and you can use it again and again.
- **The bot is called `app`.** The name `bot` is taken by the part of Phobos that has the class. It is the same with `commands`: it is not <code>discord.ext.commands</code>.

## What is it called in Phobos?

In each table, discord.py is on the left. If there is nothing on the right that does the same, the table says what to do instead.

### The bot

| discord.py | Phobos |
| --- | --- |
| <code>commands.Bot(...)</code>, <code>discord.Client(...)</code> | `bot.Bot()`. [There is only one kind](guides/bot.md) |
| <code>bot.run(token)</code> | `app.run()`. If the token is not in `DISCORD_TOKEN`, write `bot.Bot(token)` |
| <code>await bot.start(token)</code> | `await app.start()` |
| <code>setup_hook</code> | a function for [`app.run(prepare)`](guides/bot.md#do-something-before-it-connects) |
| <code>on_ready</code> | `bot.Started`, or nothing, because the log says when the bot is online. See [below](#ready-comes-early) |
| <code>bot.user</code> | `app.me` |
| <code>bot.latency</code> | [`app.latency`](guides/bot.md#what-the-bot-has), also in seconds |
| <code>activity=</code>, <code>bot.change_presence(...)</code> | [`bot.Bot(presence=gateway.playing("chess"))`](guides/bot.md#show-what-the-bot-is-doing), and later `app.gateway.update_presence(...)` |
| <code>await bot.close()</code> | [`app.stop()`](guides/bot.md#stop-it), without `await` |
| <code>bot.loop.create_task(...)</code> | `app.spawn(...)` |
| <code>bot.db = ...</code> | [`app.share(...)`](#a-database-is-shared-and-not-put-on-the-bot) |
| <code>discord.utils.setup_logging()</code> | nothing, because `app.run()` does it. Before `app.start()`, call [`logs.setup`][phobos.logs.setup] yourself |

### Events

An event has [the name that Discord gives it](guides/events.md):

| discord.py | Phobos |
| --- | --- |
| <code>@bot.event</code>, <code>@bot.listen()</code> | `@app.listen()` |
| <code>@commands.Cog.listener()</code> | `@plugin.listen()`, or `@listeners.listen()` in a class |
| <code>on_message</code> | `events.MessageCreate` |
| <code>on_message_edit</code>, <code>on_raw_message_edit</code> | `events.MessageUpdate` |
| <code>on_message_delete</code>, <code>on_raw_message_delete</code> | `events.MessageDelete` |
| <code>on_reaction_add</code>, <code>on_raw_reaction_add</code> | `events.MessageReactionAdd` |
| <code>on_member_join</code>, <code>on_member_remove</code> | `events.GuildMemberAdd`, `events.GuildMemberRemove` |
| <code>on_member_update</code> | `events.GuildMemberUpdate` |
| <code>on_member_ban</code> | `events.GuildBanAdd` |
| <code>on_guild_join</code>, <code>on_guild_remove</code> | `events.GuildCreate`, `events.GuildDelete`. See [below](#ready-comes-early) |
| <code>on_guild_channel_create</code> | `events.ChannelCreate` |
| <code>on_voice_state_update</code> | `events.VoiceStateUpdate` |
| <code>on_typing</code> | `events.TypingStart` |
| <code>on_interaction</code> | `events.InteractionCreate` |
| <code>bot.wait_for("message", check=..., timeout=30)</code> | [`await app.wait_for(events.MessageCreate, author=context.user, seconds=30)`](guides/events.md#wait-for-the-next-event). A function as `check` works too. After that time, both raise `TimeoutError` |
| <code>bot.dispatch("my_event")</code> | `app.dispatcher.dispatch(...)`, with [a class of your own](guides/events.md#events-of-your-own) |

For one class with many `on_...` methods, extend [`listeners.NamedListener`][phobos.listeners.NamedListener]. The methods have Discord's names too: `on_guild_member_add` and not <code>on_member_join</code>. A name that fits no event is an error, and it often knows what you meant:

```text
Greeter.on_message fits no event. Did you mean on_message_create?
```

### Commands

One function answers both `/roll` and `!roll`, as soon as the bot has a [`prefix`](guides/chat-commands.md). Without one, there is only `/roll`:

| discord.py | Phobos |
| --- | --- |
| <code>@bot.tree.command()</code> | `@app.command()`. If the bot has a prefix, write `chat=False` to keep it out of the chat |
| <code>@bot.hybrid_command()</code> | `@app.command()`, and `prefix="!"` for the bot |
| <code>@bot.command()</code> | the same with `@app.command(slash=False)` |
| <code>await bot.tree.sync()</code> | nothing. [Phobos uploads](guides/commands.md#when-discord-gets-your-commands) after each start and each change |
| <code>command_prefix</code> | `prefix`, and [another one for each server](guides/chat-commands.md#a-prefix-for-each-server) |
| <code>await bot.process_commands(message)</code> | nothing. A handler for messages does not disturb the commands |
| <code>app_commands.Group</code>, <code>@commands.group()</code> | [`app.group("name", "...")`](guides/commands.md#put-commands-into-a-group), and `@group.command()`. The group itself runs no code |
| <code>@app_commands.context_menu()</code> | `@app.user_command("...")` or `@app.message_command("...")` |
| <code>@app_commands.describe(...)</code> | [`Annotated[str, "Which song"]`](guides/commands.md#options) as the type of the option |
| <code>app_commands.Range</code> | [`Annotated[int, commands.integer("...", min_value=2)]`](guides/commands.md#set-limits) |
| <code>@app_commands.choices(...)</code> | [`Literal`, or `choices=`](guides/commands.md#offer-choices) |
| <code>@roll.autocomplete("sides")</code> | [`@roll.suggests("sides")`](guides/commands.md#suggest-while-someone-types) |
| <code>@app_commands.default_permissions(...)</code>, <code>nsfw</code> | [`needs=`](guides/commands.md#who-may-use-it), which also checks the person, and `nsfw=True` |
| <code>app_commands.Transformer</code>, <code>commands.Converter</code> | for a length of time, the type `datetime.timedelta`. People write `10m` or `2h30m`. For all others, take a `str`, read it in the command, and raise [`errors.BadValueError`][phobos.errors.BadValueError] if it does not fit |

The types of the options:

| discord.py | Phobos | What you get |
| --- | --- | --- |
| <code>discord.Member</code> | `models.Member` | the member, with the IDs of their roles |
| <code>discord.User</code> | `models.User` | the person, also if they are not in the server |
| <code>discord.TextChannel</code> and other channels | `models.Channel` | the channel. [`channel_types=`](guides/commands.md#set-limits) says which kinds |
| <code>discord.Role</code> | `models.Role` | the role |
| <code>discord.Attachment</code> | `models.Attachment` | the name and the size. [`await file.read()`](guides/commands.md#take-a-file) returns what is inside |

In chat, two things are different. If the last option is a text, it gets the rest of the message. In discord.py, that needs a `*` in front of it. And if somebody writes too many words, the command does not run, and the person reads why. discord.py ignores such words.

### Answers

| discord.py | Phobos |
| --- | --- |
| <code>interaction.response.send_message("Hi")</code>, <code>ctx.send("Hi")</code> | `await context.respond("Hi")` |
| <code>interaction.followup.send("More")</code> | `context.respond` again, as often as you want |
| <code>message = await ctx.send("Hi")</code>, <code>interaction.original_response()</code> | [`answer = await context.respond("Hi")`](guides/commands.md#answer). It has `answer.edit(...)` and `answer.delete()`. If you need the message, write `await answer.fetch_message()` |
| <code>ephemeral=True</code> | `private=True`, or `ephemeral=True` for the whole command. After `!roll`, the answer comes [as a direct message](guides/chat-commands.md#what-is-different-in-chat) |
| <code>interaction.response.defer()</code> | nothing. After 2 seconds, [Phobos tells Discord](guides/commands.md#answer) that the bot is thinking |
| <code>interaction.response.edit_message(...)</code>, <code>interaction.edit_original_response(...)</code> | `await context.update(...)`. After a click, it always changes the message with the button. In a command, it changes your first answer |
| <code>interaction.response.send_modal(...)</code> | `await context.open_form(...)` |
| <code>interaction.user</code>, <code>ctx.author</code> | `context.user`. The roles are in `context.member` |
| <code>interaction.guild</code> | `context.guild_id`, or `await context.fetch_guild()` |
| <code>interaction.channel.send("Hi")</code> | `channel = await context.fetch_channel()`, then `await channel.send("Hi")` |
| <code>interaction.permissions</code>, <code>interaction.app_permissions</code> | `await context.fetch_permissions()`, `await context.fetch_own_permissions()` |
| <code>interaction.locale</code> | `context.locale` |
| <code>ctx.message</code>, <code>interaction.message</code> | `context.message`. After a slash command, it is `None` |

### Messages

| discord.py | Phobos |
| --- | --- |
| <code>send("Hi", embed=card)</code> | `send("Hi", embeds=[card])`, or only `send(card)` |
| <code>silent=True</code>, <code>suppress_embeds=True</code> | `silent=True`, `previews=False` |
| <code>discord.Embed</code> with <code>set_footer</code>, <code>add_field</code> | [`layouts.Embed("Title", "Text", footer="...", fields=[...])`](guides/layouts.md#an-embed), with everything in one call |
| <code>discord.Color.red()</code> | `layouts.Color.RED`, or a number such as `0xE74C3C` |
| <code>discord.File("cat.png")</code> | [`layouts.File.from_path("cat.png")`](guides/layouts.md#files-and-pictures) |
| <code>discord.Poll</code> | [`layouts.Poll("Where?", ["Here", "There"])`](guides/layouts.md#a-poll) |
| <code>discord.AllowedMentions</code> | [`layouts.Mentions`](guides/layouts.md#whom-a-message-pings) |
| <code>message.channel.send("Hi")</code> | `await event.respond("Hi")` |
| <code>message.reply("Hi")</code> | `await event.reply("Hi")`, without a ping for the author |
| <code>message.add_reaction(...)</code> | `await event.react(...)` |
| <code>message.created_at</code> | the same, or `message.timestamp` |
| <code>channel.history(limit=50)</code> | `channel.history(most=50)` |
| <code>message.attachments[0].read()</code> | the same. `read(most=1_000_000)` refuses a bigger file |
| <code>channel.purge(limit=50)</code> | `channel.purge(50)`. Pinned messages and those that are older than two weeks stay |
| <code>channel.typing()</code> | the same, but send the answer after the block |
| <code>discord.utils.format_dt(...)</code>, <code>discord.utils.escape_markdown(...)</code> | [`markdown.time(...)`][phobos.markdown.time], [`markdown.escape(...)`][phobos.markdown.escape] |

### Buttons, menus and forms

| discord.py | Phobos |
| --- | --- |
| <code>discord.ui.View</code> with <code>@discord.ui.button()</code> | [`@app.button("yes", "Yes")`](guides/components.md#a-button) for each button, and `components=[yes.build(), no.build()]` in the message |
| <code>discord.ui.Button(url=...)</code> | `layouts.link("Our website", "https://example.com")` |
| <code>discord.ui.DynamicItem</code>, <code>bot.add_view(...)</code> | nothing. Every button [remembers what it is about](guides/components.md#a-button-that-remembers), and works after a restart |
| <code>discord.ui.Select</code>, <code>discord.ui.UserSelect</code> and others | [`@app.menu(...)`](guides/components.md#a-menu). The type of the parameter says what people pick |
| <code>discord.ui.Modal</code> | [`@app.form(...)`](guides/components.md#a-form) |
| <code>discord.ui.TextInput</code> | `components.TextField`. For a <code>default</code>, write `build(filled={"name": "Ada"})` |
| <code>View.interaction_check</code> | `build(only_for=person)`, or `checks=` of the button, the same ones as for commands |
| <code>View.on_timeout</code> | nothing. A button has no timeout, but you can [put an end into its state](guides/components.md#a-button-that-remembers) |
| <code>discord.ui.LayoutView</code> | [`layouts.layout(...)`](guides/layouts.md#a-layout) |
| <code>discord.ui.Container</code>, <code>discord.ui.TextDisplay</code> | `layouts.box`, `layouts.text` |
| <code>discord.ui.Section</code>, <code>discord.ui.Separator</code> | `layouts.section`, `layouts.separator` |
| <code>discord.ui.Thumbnail</code>, <code>discord.ui.MediaGallery</code> | `layouts.picture`, or [`models.MediaGallery`](guides/layouts.md#parts-without-a-function) for several pictures |

### Cogs and extensions

| discord.py | Phobos |
| --- | --- |
| <code>commands.Cog</code>, and the file with it | [`plugins.Plugin`](guides/plugins.md) |
| <code>async def setup(bot)</code> | a variable `plugin`, or [a function `create(app)`](guides/plugins.md#what-the-file-must-have) if the plugin needs the bot |
| <code>await bot.load_extension("cogs.dice")</code> | `await app.plugins.load_file("features.dice")`, or `load_folder` for all of them |
| <code>bot.reload_extension("cogs.dice")</code>, <code>bot.unload_extension("cogs.dice")</code> | [`await app.plugins.reload("dice")`](guides/plugins.md#change-the-code-while-the-bot-runs), `await app.plugins.unload("dice")`, with the name of the plugin and not of its file |
| <code>cog_load</code> | `on_load`, with [a scope that closes everything again](guides/plugins.md#open-something-and-close-it-again) |
| <code>cog_unload</code> | mostly nothing. Phobos takes away commands, handlers, timers and jobs of the plugin |
| <code>cog_check</code> | [`checks`](guides/plugins.md#rules-for-the-whole-plugin) of the plugin |

### Checks and timers

| discord.py | Phobos |
| --- | --- |
| <code>app_commands.checks.has_permissions(...)</code> | [`needs=`](guides/commands.md#who-may-use-it) of the command, the button or the group |
| <code>app_commands.checks.bot_has_permissions(...)</code> | [`checks=[hooks.BotNeeds(...)]`](guides/permissions-and-checks.md#ready-checks) |
| <code>app_commands.checks.has_role(...)</code>, <code>commands.is_owner()</code> | `hooks.HasRole(ROLE_ID)`, `hooks.OnlyFor(YOUR_ID)`. Both stand in `checks=` |
| <code>app_commands.checks.cooldown(2, 60)</code> | [`checks=[hooks.Cooldown(2, seconds=60)]`](guides/permissions-and-checks.md#not-too-often) |
| <code>commands.max_concurrency(...)</code> | [`hooks=[hooks.Limit(1)]`](guides/permissions-and-checks.md#not-twice-at-the-same-time) |
| <code>commands.guild_only()</code> | [`guild_only=True`](guides/commands.md#who-may-use-it), which also hides the command in direct messages |
| <code>commands.check(...)</code>, <code>app_commands.check(...)</code> | [an `async def` that raises an error, or returns `False`](#a-check-that-returns-nothing-lets-people-in) |
| <code>@bot.check</code>, <code>CommandTree.interaction_check</code> | [`bot.Bot(checks=[...])`](guides/permissions-and-checks.md#for-many-commands-at-once), also for buttons and forms |
| <code>before_invoke</code>, <code>after_invoke</code> | [one hook for both](guides/permissions-and-checks.md#do-something-before-and-after) |
| <code>@tasks.loop(minutes=5)</code> and <code>start()</code> | `@app.every(minutes=5)`, and nothing to start |
| <code>@tasks.loop(time=...)</code> | [`@app.daily(...)`](guides/timers.md#every-day-at-nine) |

A cooldown counts for each person. If you do not say anything, <code>commands.cooldown</code> for commands in chat counts for all people together. For that, write `by=hooks.everyone`. It is the same with `hooks.Limit` and <code>commands.max_concurrency</code>.

### Servers, members and roles

| discord.py | Phobos |
| --- | --- |
| <code>message.guild</code>, <code>message.channel</code> | `await event.fetch_guild()`, `await event.fetch_channel()`, or [the cache](guides/cache.md) |
| <code>bot.guilds</code>, <code>bot.get_guild(...)</code>, <code>bot.get_channel(...)</code> | `app.cache.guilds`, `app.cache.guilds.get(...)`, `app.cache.channels.get(...)`, if the bot has a cache |
| <code>bot.fetch_guild(...)</code>, <code>bot.fetch_user(...)</code> | `app.rest.get_guild(...)`, `app.rest.get_user(...)` |
| <code>bot.get_channel(channel_id).send("Hi")</code> | `await app.rest.send_message(channel_id, "Hi")`, without a cache |
| <code>guild.get_member(...)</code> | `await guild.fetch_member(...)`, or [a cache that has the people](guides/cache.md#the-people-of-a-server) |
| <code>guild.create_text_channel("news")</code> | `await guild.create_channel(name="news")` |
| <code>member.add_roles(...)</code> | `await member.add_role(...)`, one at a time |
| <code>member.kick()</code>, <code>member.timeout(...)</code> | the same. [Moderation](guides/moderation.md) has the whole commands |
| <code>member.ban()</code> | `await member.ban()`, which [deletes no messages](#a-ban-deletes-no-messages) |
| <code>user.name</code>, <code>member.name</code> | `user.username`, and `member.user` is the user. `mention` and `display_name` are the same |
| <code>user.display_avatar.url</code> | `user.avatar_url`, or `member.find_avatar_url()` for the picture in this server |
| <code>member.id</code>, <code>member.created_at</code> | the same |
| <code>member.guild_permissions</code> | `await member.fetch_permissions()`, or `guild.find_permissions(member)` |
| <code>channel.permissions_for(member)</code> | `await member.fetch_channel_permissions(channel)` |
| <code>channel.set_permissions(role, send_messages=False)</code> | `channel.change_permissions(role, deny=...)`. In Phobos, `channel.set_permissions` replaces all that was there |
| <code>discord.Object(role_id)</code> | only the number |
| <code>discord.utils.get(guild.roles, name="Pilots")</code> | [`models.find(guild.roles, name="Pilots")`][phobos.models.find] |
| <code>member.top_role > other.top_role</code> | `guild.outranks(member, other)`, or [`await context.check_rank(other)`](guides/permissions-and-checks.md#who-stands-above-whom) in a command |

### Everything else

| discord.py | Phobos |
| --- | --- |
| <code>discord.Intents.default()</code> | `intents.UNPRIVILEGED`. A bot has it without being told |
| <code>discord.Intents.all()</code> | `intents.UNPRIVILEGED | intents.PRIVILEGED` |
| <code>intents.message_content = True</code> | [add `intents.Intents.MESSAGE_CONTENT`](guides/intents.md#read-the-text-of-messages), as in [the bot above](#the-same-bot-twice) |
| <code>discord.Permissions</code> | [`permissions.Permissions`][phobos.permissions.Permissions]. Ask it with `allows(...)` |
| <code>discord.Webhook.from_url(...)</code> | [`restful.WebhookClient(...)`](guides/webhooks.md) |
| <code>discord.utils.oauth_url(...)</code> | [`oauth.authorize_url(...)`](guides/people.md#an-invite-link-for-your-bot) |
| <code>commands.AutoShardedBot</code> | [`sharding.ShardedGateway`](guides/sharding.md), which needs the number of shards |
| <code>await voice_channel.connect()</code> | [`async with app.join_call(voice_channel) as call:`][phobos.bot.Bot.join_call]. At its end, the bot leaves |
| <code>voice_client.pause()</code>, <code>resume()</code> | [`call.pause()`][phobos.voice.VoiceClient.pause], [`call.resume()`][phobos.voice.VoiceClient.resume] |
| <code>voice_client.stop()</code>, a queue | [`voice.Player`][phobos.voice.Player], with `skip` and `stop` |
| <code>discord.PCMVolumeTransformer</code> | `audio.open_file("song.mp3", volume=0.5)` |
| <code>discord.FFmpegPCMAudio("song.mp3")</code> | `audio.open_file("song.mp3")`, with the [extra](guides/voice.md#what-you-need) `audio`. You do not need the program FFmpeg |
| <code>discord.Forbidden</code>, <code>discord.NotFound</code>, <code>discord.HTTPException</code> | `errors.ForbiddenError`, `errors.NotFoundError`, `errors.HTTPError` |
| <code>commands.CheckFailure</code>, <code>app_commands.CheckFailure</code> | `errors.CheckFailedError` |
| <code>@bot.tree.error</code>, <code>on_command_error</code> | [`@app.handles_errors`](guides/errors-and-logging.md#handle-an-error-yourself) for commands and buttons. A check that says no does not get there |
| <code>@roll.error</code> | `@roll.handles_errors` |
| no part for tests | [`testing.run`](guides/testing.md) and more |

## The differences that bite

The first ones are the worst, because no person sees them. Everything looks fine, but the bot does the wrong thing.

### A check that returns nothing lets people in

In discord.py, a check says no with `return False`. The same works in Phobos: everything that counts as false refuses. But `None` lets people **in**, because a check without `return` gives that. So this one opens in a direct message, where `context.member` is `None`:

```python
STAFF_ID = 1100000000000000000  # The ID of a role.


async def wrong(context: bot.Context) -> object:
    return context.member and context.member.has_role(STAFF_ID)


async def right(context: bot.Context) -> None:
    if context.member is None or not context.member.has_role(STAFF_ID):
        raise errors.CheckFailedError("Only the staff may do that.")
```

The person reads the text of the error, so you do not need a handler for it. For a permission or a role, take [a ready check](guides/permissions-and-checks.md#ready-checks). Go through all your own checks, one by one, and test that they say no.

Do not wait for your type checker here. Mypy and Pyright say nothing about a check that returns `None`. They do find many other mistakes, such as a wrong name behind `event.` or a wrong argument. [Types](guides/typing.md) shows how to use them.

### The first start replaces your commands

Phobos uploads all commands of the bot in one list, and this list takes the place of the old one. So when you start your new bot with the token of the old one, the commands that you uploaded with <code>tree.sync()</code> are gone, also those that you have not written again yet. [Try the new bot with a second app](#1-make-a-second-app).

There is one exception. Commands that you gave to a single server with <code>tree.sync(guild=...)</code> stay there. People then see a command twice, or one that the new bot does not know. This function takes them away. Call it once in [`prepare`](guides/bot.md#do-something-before-it-connects):

```python
SERVER_ID = 1100000000000000000  # The server that has the old commands.


async def remove_old_commands() -> None:
    application = await app.rest.get_current_application()
    await app.rest.bulk_overwrite_guild_application_commands(
        application.id, SERVER_ID, commands=[]
    )
```

### Roles are IDs

`member.roles` holds the IDs of the roles, and not the roles themselves. `role in member.roles` works, and so does `member.has_role(role)`. But a loop over `member.roles` gives you numbers without a name. The names are in `guild.roles`:

```python
names = [role.name for role in guild.roles if member.has_role(role)]
```

### An edit replaces the whole message

In discord.py, <code>message.edit(content="Done")</code> changes the text, and the embed stays. In Phobos, the message looks exactly like the new one after `edit` and `update`. What you leave out is gone: the text, embeds, buttons and files. [Change a message](guides/layouts.md#change-a-message) has a good way to deal with it.

### A ban deletes no messages

In discord.py, <code>member.ban()</code> also deletes what the person has written in the last day, if you do not say anything else. In Phobos, their messages stay. To delete them too, write `await member.ban(delete_message_seconds=datetime.timedelta(days=1))`.

### A loop reads everything

<code>channel.history()</code> stops after 100 messages, and <code>guild.fetch_members()</code> after 1,000 people. In Phobos, both go on until the end. In an old channel, that can take a very long time. Say how many you want:

```python
async for old in channel.history(most=100):
    print(old.content)
```

### Roles and @everyone get no ping

In discord.py, a message pings whatever stands in it, as long as you do not set <code>allowed_mentions</code>. A message of Phobos pings only people. A role still looks like a mention, but nobody gets a notification. If you want one, [name the role](guides/layouts.md#whom-a-message-pings).

### `Ready` comes early

`events.Ready` is the event as Discord sends it. The servers of the bot are not there yet, and it can come more than once. For work that needs the servers, take [`bot.Started`][phobos.bot.Started]. It waits for them, as <code>on_ready</code> does, but it comes only once.

The servers follow, and each one is an `events.GuildCreate`. So this event is not the same as <code>on_guild_join</code>: it comes for **every** server at each start. If you send a greeting there, all servers get it again after every restart. Look at `event.is_new` first:

```python
@app.listen()
async def say_hello(event: events.GuildCreate) -> None:
    if event.is_new and event.system_channel_id is not None:
        await app.rest.send_message(event.system_channel_id, "Hello!")
```

In the same way, `events.GuildDelete` also comes when Discord has a problem. Look at `event.is_outage` before you delete the data of a server.

### A timer waits before its first run

<code>tasks.loop(hours=1)</code> runs at once, and then each hour. `@app.every(hours=1)` runs for the first time [after one hour](guides/timers.md#when-the-first-run-comes). With `now=True`, it runs at once too.

An error is different too. After an error that it does not know, <code>tasks.loop</code> stops until you start it again. A timer of Phobos writes the error into the log, and comes back the next time.

### Fields of an embed stand below each other

`layouts.Field` has `inline=False` if you do not say anything. In discord.py, it is <code>inline=True</code>. So your embeds look different until you add `inline=True`.

### An event has IDs, and no server

A `message` in discord.py leads you to its channel and its server. An event of Phobos has only what Discord has sent. That is mostly an ID:

| You look for | You write |
| --- | --- |
| the server | `event.guild_id` |
| the channel | `event.channel_id` |
| who has written | `event.author`, which is always a user and never a member |
| their roles and their nickname | `event.member`. It is `None` in a direct message |

With an ID, you can do almost everything. `await app.rest.send_message(channel_id, "Hi")` needs no channel object, and it asks Discord for nothing else.

### Nothing is remembered

discord.py remembers servers, channels, roles and the last 1,000 messages from the start. A bot of Phobos remembers nothing, until you [give it a cache](guides/cache.md):

```python
app = bot.Bot(cache=cache.Cache(messages=1000, voice_states=True))
```

The cache does not know who is online. [What it does not know](guides/cache.md#what-it-does-not-know) shows how to remember more.

It has a good side. <code>on_message_delete</code> and <code>on_reaction_add</code> stay silent for messages that are not in the cache of discord.py. The events of Phobos come for every message, like the <code>on_raw_...</code> events. For <code>before</code> in <code>on_message_edit</code> and <code>on_member_update</code>, ask the cache: [`app.cache.before(event)`](guides/cache.md#messages-and-what-was-there-before).

### An object does not change

A model in Phobos stays as it was when it came from Discord. If you write `role.name = "Pilots"`, you get an error:

```text
AttributeError: immutable type: 'Role'
```

A `member` in your hand also does not notice that somebody took away one of their roles. A method that changes something returns a new object, so take that one: `role = await role.edit(name="Pilots")`.

Embeds and messages are the same. There is no <code>add_field</code>. Collect the fields in a list first, and then make the embed.

### A button keeps its data in itself

A <code>discord.ui.View</code> lives in the memory of the bot. After 180 seconds without a click, or after a restart, its buttons are dead, unless you do more for them. In Phobos, there is no such object. What a button has to know is its [state](guides/components.md#a-button-that-remembers), and Discord keeps it in the `custom_id` of the button:

```python
class Vote(models.Model, frozen=True, kw_only=True):
    song_id: int


@app.button("vote", "I like it", Vote)
async def vote(context: bot.Context, state: Vote) -> None:
    await context.respond(f"One more for {state.song_id}.", private=True)


await channel.send("Song 7", components=[vote.build(Vote(song_id=7))])
```

There is little space, because a `custom_id` has at most 100 characters. If you have put a list or an open game into <code>self</code>, store it in a database, and put only its number into the state.

Everybody can click a button for as long as the message exists. If it belongs to one person, write `vote.build(state, only_for=context.user)`. Everybody else then reads "This is not for you."

### `self` is a copy

A command or a button can be a class. There is one object of it, and it serves all people. For each use, Phobos works with a copy. So `self.count += 1` counts nothing, because the copy is thrown away. [One object for everybody](guides/commands.md#one-object-for-everybody) shows where to put such things. A plugin is not copied. In a plugin, `self` works as in a cog.

### A database is shared, and not put on the bot

Many bots write <code>bot.db = ...</code> and read it everywhere. In Phobos, you share an object, and a function asks for it by its type:

```python
class Database:
    async def count_coins(self, user_id: int) -> int:
        return 5


app.share(Database, Database())


@app.command()
async def coins(
    context: bot.Context, database: shared.Shared[Database]
) -> None:
    """See how many coins you have."""
    number = await database.count_coins(context.user.id)
    await context.respond(f"You have {number}.")
```

If nobody has shared it, the bot does not start, and it says which command is waiting for it. Timers can ask too, but checks cannot. [Shared values](guides/shared-values.md#who-can-ask) shows what to do there.

## What Phobos does not have

discord.py can do all this, and Phobos cannot, or you have to write it yourself:

- **Commands**
    - No `!help` that writes itself. [A small one](guides/commands.md#show-a-list-of-all-commands) is easy to make.
    - No converters and transformers of your own, no <code>Greedy</code>, no <code>FlagConverter</code>. In chat, an option for a member needs a mention. Their name or ID is not enough.
    - No option for "a person or a role".
    - No <code>ctx.invoke</code>. If two commands do the same work, put it into a function of its own.
    - No commands for only some servers, except [by hand](guides/commands.md#when-discord-gets-your-commands).
    - No <code>Translator</code>. You can write the names in other languages into [`to_model`](guides/commands.md#who-may-use-it).
- **Checks**
    - No check that finds the owner of the bot by itself. `hooks.OnlyFor` wants the ID.
    - No cooldown that changes from person to person, and no way to set one back.
- **Buttons and forms**
    - No class that holds several buttons together, as <code>View</code> does.
    - A form has no menus for people, roles or channels.
- **Messages**
    - No <code>delete_after</code> and no <code>forward</code>.
    - The answers of a poll have no emojis.
- **Events and the cache**
    - No events such as <code>on_command</code> and <code>on_command_completion</code>. A [hook](guides/permissions-and-checks.md#do-something-before-and-after) for the whole bot can do that.
    - No <code>on_error</code> for events. Errors go into the log.
    - No presences in the cache.
- **Timers**
    - No <code>count</code>, <code>change_interval</code>, <code>before_loop</code> or <code>after_loop</code>. The guide shows [how to start a timer](guides/timers.md#when-the-first-run-comes) only when the bot is online, in the place of <code>bot.wait_until_ready()</code>.
- **Voice**
    - Only files. With FFmpeg, discord.py can also play from an address on the internet.
- **Around it**
    - No webhook client without `async`, as <code>SyncWebhook</code> is.
    - No bot that chooses the number of its shards by itself. [A few lines](guides/sharding.md#let-discord-choose-the-number) do it.
    - No setting for a <code>proxy</code>.
    - No Python older than 3.12. discord.py works from 3.8.

Then there is something that no table shows. Many bots have used discord.py for years, and for most questions, somebody has written down the answer. Phobos is new.

In the other direction, Phobos has things that discord.py does not: before it connects, it [looks at your whole bot](guides/errors-and-logging.md#mistakes-before-the-start) and names what cannot work, it can [test a command](guides/testing.md) without Discord, it can [hear the others](guides/voice.md#hear-the-others) in a voice channel, and it can take [commands over HTTP](guides/http-endpoint.md).

## Move your bot, step by step

Do not change your old bot. Write the new one beside it, one feature after the other, and switch when it can do everything that you need.

### 1. Make a second app

In the [Developer Portal](https://discord.com/developers/applications), make a new app with a token of its own, and invite it into a server where you can try things. [Your first bot](tutorial/first-bot.md#3-create-the-app) shows each click. If your bot needs a privileged intent, turn it on for the new app too.

Do not try the new bot with the old token. The first start [replaces your commands](#the-first-start-replaces-your-commands), and if both programs run, both react to each message.

### 2. Make a new project

Phobos needs Python 3.12 or newer. Make a new folder with `uv init`, and add Phobos there:

--8<-- "install.md"

If your bot uses voice, you cannot have both libraries in one project. <code>discord.py[voice]</code> and `phobos-discord[voice]` want different versions of the package PyNaCl.

### 3. Start with an empty bot

```python title="bot.py"
from phobos import bot
from phobos import intents

app = bot.Bot(
    intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT,
    prefix="!",
)


async def prepare() -> None:
    await app.plugins.load_folder("features")


app.run(prepare)
```

Take over your intents, and leave out `MESSAGE_CONTENT` and `prefix` if you have only slash commands. What was in <code>setup_hook</code> goes into `prepare`: open the database, [share it](#a-database-is-shared-and-not-put-on-the-bot), load the plugins. `features` is a folder beside `bot.py`, with one file for each plugin. An empty folder is an error, so start the bot after the next step.

### 4. Move one cog after the other

Start with a small one. This cog counts what people write, and prints a number each hour:

=== "discord.py"

    <!-- unchecked: This is discord.py. -->

    ```python title="cogs/activity.py"
    import collections

    import discord
    from discord import app_commands
    from discord.ext import commands
    from discord.ext import tasks


    class Activity(commands.Cog):
        def __init__(self) -> None:
            self.counts = collections.Counter[int]()

        async def cog_load(self) -> None:
            self.report.start()

        async def cog_unload(self) -> None:
            self.report.cancel()

        @commands.Cog.listener()
        async def on_message(self, message: discord.Message) -> None:
            self.counts[message.author.id] += 1

        @app_commands.command()
        async def activity(self, interaction: discord.Interaction) -> None:
            """See how much you write."""
            await interaction.response.send_message(
                f"{self.counts[interaction.user.id]} messages."
            )

        @tasks.loop(hours=1)
        async def report(self) -> None:
            print(self.counts.total(), "messages")


    async def setup(bot: commands.Bot) -> None:
        await bot.add_cog(Activity())
    ```

=== "Phobos"

    ```python title="features/activity.py"
    import collections

    from phobos import events
    from phobos import plugins

    plugin = plugins.Plugin("activity")
    counts = collections.Counter[int]()


    @plugin.listen()
    async def count(event: events.MessageCreate) -> None:
        counts[event.author.id] += 1


    @plugin.command()
    async def activity(context: plugins.Context) -> None:
        """See how much you write."""
        await context.respond(f"{counts[context.user.id]} messages.")


    @plugin.every(hours=1)
    async def report() -> None:
        print(counts.total(), "messages")
    ```

The timer starts and stops with the plugin, so you can forget about `start` and `cancel`. `load_folder` finds the variable `plugin`, so there is no `setup`. If you like a class with `self` more, a plugin can be [one](guides/plugins.md#a-function-or-a-class) too.

For each cog, look at these things:

1. Every command: `ctx` and `interaction` become `context`, and most ways to answer become `context.respond`. It also needs a line in `"""` that says what it does. Phobos refuses a command without one.
2. Every option: change the types as in [the table](#commands).
3. Every check: no way through it may [return nothing](#a-check-that-returns-nothing-lets-people-in) by accident.
4. Every event: change the name, and look for `.guild`, `.channel` and old messages.
5. Every `edit`: name everything that should stay.

### 5. Write tests

With Phobos, a test runs a command without Discord and without a token. Begin with the commands that not everybody may use. This one has the check from [above](#a-check-that-returns-nothing-lets-people-in):

```python
@commands.command(checks=[right])
async def secrets(context: bot.Context) -> None:
    """Show what only the staff may see."""
    await context.respond("Here they are.", private=True)


async def test_a_stranger_gets_nothing() -> None:
    answers = await testing.run(secrets)

    assert answers[0].content == "Only the staff may do that."
```

[Testing](guides/testing.md) shows how to start it, and what else you can test: options, buttons, events and plugins. Let mypy or pyright read the program too. They find most names that have changed.

### 6. Switch

1. Stop the old bot, and make sure that it does not start again by itself.
2. Did you give commands to a single server? Then [take them away](#the-first-start-replaces-your-commands) at the first start.
3. Start the new bot with the old token.
4. Send the messages with buttons again, and delete the old ones. Phobos cannot know the buttons of discord.py. If somebody clicks one, the bot does nothing, and the log says `Someone used a button or a form that is not from Phobos.`

If something goes wrong, stop the new bot and start the old one. After a <code>tree.sync()</code>, its commands are back. Those for a single server need <code>tree.sync(guild=...)</code>.

--8<-- "help.md"

## Next

- [Your first bot](tutorial/first-bot.md): the tutorial starts from zero, and it is short if you know Discord
- [Plugins](guides/plugins.md): what a cog becomes
- [Moderation](guides/moderation.md): a whole plugin, with its tests
- [Buttons, menus and forms](guides/components.md): the part that differs most
- [Security](guides/security.md): what a bot must not do by accident
