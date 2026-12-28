# Coming from discord.js

This page is for people who have written a bot with discord.js. It shows the same bot in both libraries, says what each thing is called in Phobos, and warns you about the differences that you do not see at once.

--8<-- "state.md"

discord.js is older, and it can do some things that Phobos cannot. Read [what is missing](#what-phobos-does-not-have) before you move a bot that people need. All names of discord.js on this page are from version 14.29.0.

## The same bot twice

This bot answers `/roll`, and it reacts to every message that has the word "dice" in it:

=== "discord.js"

    ```javascript title="bot.js"
    const {
      Client,
      Events,
      GatewayIntentBits,
      SlashCommandBuilder,
    } = require("discord.js");

    const client = new Client({
      intents: [
        GatewayIntentBits.Guilds,
        GatewayIntentBits.GuildMessages,
        GatewayIntentBits.MessageContent,
      ],
    });

    const roll = new SlashCommandBuilder()
      .setName("roll")
      .setDescription("Roll a die")
      .addIntegerOption((option) =>
        option
          .setName("sides")
          .setDescription("How many sides")
          .setMinValue(2)
          .setMaxValue(100),
      );

    client.once(Events.ClientReady, async () => {
      await client.application.commands.set([roll]);
    });

    client.on(Events.InteractionCreate, async (interaction) => {
      if (!interaction.isChatInputCommand()) return;
      if (interaction.commandName !== "roll") return;
      const sides = interaction.options.getInteger("sides") ?? 6;
      const number = Math.floor(Math.random() * sides) + 1;
      await interaction.reply(`You rolled ${number}.`);
    });

    client.on(Events.MessageCreate, async (message) => {
      if (!message.author.bot && message.content.includes("dice")) {
        await message.react("🎲");
      }
    });

    client.login();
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
            await event.react("🎲")


    app.run()
    ```

Four things are different:

- **The function is the command.** Its name, its parameters and the text in `"""` become what Discord shows. There is no builder.
- **Nobody asks which command it was.** Each command has its own function, and each event too. The type behind the colon says which event it is.
- **There is no upload script.** Phobos sends the commands to Discord after each start and each change.
- **`app.run()` is the last line.** It waits until the bot ends, so nothing below it runs.

Both read the token from `DISCORD_TOKEN`.

## A little Python

[The tutorial](tutorial/first-bot.md) starts from zero. This is what you look for first:

| JavaScript | Python |
| --- | --- |
| <code>npm init</code>, <code>npm install</code>, <code>package.json</code> | `uv init`, `uv add`, `pyproject.toml` |
| <code>node bot.js</code>, <code>dotenv</code> | `uv run bot.py`, `uv run --env-file .env bot.py` |
| <code>const { Client } = require("discord.js")</code> | `from phobos import bot`, and then `bot.Bot`. Import the part, not the class |
| <code>async (interaction) => { ... }</code> | `async def name(context: bot.Context) -> None:`, and the code below it, four spaces to the right |
| an object with options: <code>{ content: "Hi", tts: true }</code> | names in the call: `respond("Hi", private=True)` |
| <code>null</code>, <code>undefined</code> | `None`. Ask with `is None` |
| <code>&#96;Hi, ${name}&#96;</code> | `f"Hi, {name}"` |
| <code>Collection</code> | a `dict`, or a list. In the place of <code>filter</code> and <code>map</code>, there is `[role.name for role in roles if role.hoist]` |
| <code>roles.cache.find((role) => role.name === "Pilots")</code> | [`models.find(roles, name="Pilots")`][phobos.models.find] |
| <code>setTimeout(work, 60_000)</code> | `app.spawn(work(), after=60)` |
| <code>Promise.all([one(), two()])</code> | `await asyncio.gather(one(), two())` |
| <code>try</code> and <code>catch</code> | `try:` and `except errors.ForbiddenError:` |
| <code>channelId</code>, <code>displayName</code> | `channel_id`, `display_name`. Only classes begin with a big letter |

## What is it called in Phobos?

In each table, discord.js is on the left. If there is nothing on the right that does the same, the table says what to do instead.

### The bot

| discord.js | Phobos |
| --- | --- |
| <code>new Client({ intents })</code> | [`bot.Bot()`](guides/bot.md) |
| <code>client.login(token)</code> | `app.run()`. If the token is not in `DISCORD_TOKEN`, write `bot.Bot(token)` |
| <code>GatewayIntentBits.Guilds</code> and others | nothing. A bot has [all normal intents](guides/intents.md) without being told |
| <code>GatewayIntentBits.MessageContent</code> | `intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT`, with a `|` and not as a list |
| <code>partials: [Partials.Message]</code> | nothing. The events come for old messages too |
| <code>Events.ClientReady</code> | [`bot.Started`][phobos.bot.Started], or nothing, because the log says when the bot is online. Work before the start goes into [`app.run(prepare)`](guides/bot.md#do-something-before-it-connects) |
| <code>client.user</code> | `app.me` |
| <code>client.user.setPresence(...)</code>, <code>presence:</code> | [`bot.Bot(presence=gateway.playing("chess"))`](guides/bot.md#show-what-the-bot-is-doing), and later `app.gateway.update_presence(...)` |
| <code>client.ws.ping</code> | [`app.latency`](guides/bot.md#what-the-bot-has), in seconds |
| <code>client.destroy()</code> | [`app.stop()`](guides/bot.md#stop-it), without `await` |
| <code>client.db = ...</code> | [`app.share(...)`](guides/shared-values.md). A command asks for it by its type |
| <code>ShardingManager</code> | [`sharding.ShardedGateway`](guides/sharding.md), in one program |

### Events

An event has [the name that Discord gives it](guides/events.md), and mostly this is the name from discord.js:

| discord.js | Phobos |
| --- | --- |
| <code>client.on(Events.MessageCreate, ...)</code> | `@app.listen()` above a function with `event: events.MessageCreate` |
| <code>Events.MessageUpdate</code>, <code>Events.MessageDelete</code> | the same names. For the old message, ask [`app.cache.before(event)`](guides/cache.md#messages-and-what-was-there-before) |
| <code>Events.MessageBulkDelete</code> | `events.MessageDeleteBulk` |
| <code>Events.MessageReactionAdd</code>, <code>Events.GuildMemberAdd</code>, <code>Events.GuildBanAdd</code> | the same names |
| <code>Events.GuildCreate</code>, <code>Events.GuildDelete</code> | the same names, but they come more often. See [below](#guildcreate-comes-for-every-server) |
| <code>Events.GuildRoleCreate</code>, <code>Events.ChannelCreate</code>, <code>Events.ThreadCreate</code> | the same names |
| <code>Events.VoiceStateUpdate</code>, <code>Events.TypingStart</code> | the same names |
| <code>Events.InteractionCreate</code> | nothing. Commands, buttons and forms have functions of their own |
| <code>Events.Error</code> | nothing. An error in a function goes to the log, and the bot goes on |
| <code>client.once(...)</code>, <code>channel.awaitMessages(...)</code> | [`await app.wait_for(events.MessageCreate, author=context.user, seconds=60)`](guides/events.md#wait-for-the-next-event) |
| <code>message.createReactionCollector(...)</code> | `with app.stream(events.MessageReactionAdd) as reactions:` |

### Commands

| discord.js | Phobos |
| --- | --- |
| <code>new SlashCommandBuilder()</code> | [`@app.command()`](guides/commands.md) above a function |
| <code>addStringOption(...)</code>, <code>options.getString("song")</code> | a parameter `song: str` |
| <code>addIntegerOption</code>, <code>addNumberOption</code>, <code>addBooleanOption</code> | `int`, `float`, `bool` |
| <code>addUserOption</code> | `models.Member`, or `models.User` for people who are not in the server |
| <code>addChannelOption</code>, <code>addRoleOption</code>, <code>addAttachmentOption</code> | `models.Channel`, `models.Role`, `models.Attachment` |
| <code>setDescription(...)</code> of an option | [`Annotated[str, "Which song"]`](guides/commands.md#options) as the type |
| <code>setRequired(true)</code> | nothing. An option without a default is required. With `= None`, people can leave it out |
| <code>setMinValue</code>, <code>setMaxLength</code>, <code>addChannelTypes</code> | [`commands.integer("...", min_value=2)`](guides/commands.md#set-limits) and others |
| <code>addChoices(...)</code> | [`Literal["tea", "coffee"]`, or `choices=`](guides/commands.md#offer-choices) |
| <code>setAutocomplete(true)</code>, <code>interaction.respond(...)</code> | [`@play.suggests("song")`](guides/commands.md#suggest-while-someone-types) |
| text such as <code>10m</code> and a package that reads it | the type `datetime.timedelta` |
| <code>addSubcommand(...)</code> | [`music = app.group("music", "...")`](guides/commands.md#put-commands-into-a-group), and `@music.command()` |
| <code>ContextMenuCommandBuilder</code> | [`@app.user_command("...")`, `@app.message_command("...")`](guides/commands.md#a-right-click) |
| <code>client.application.commands.set(...)</code>, <code>Routes</code> | nothing. [Phobos uploads](guides/commands.md#when-discord-gets-your-commands) |
| <code>setDefaultMemberPermissions(...)</code>, <code>member.permissions.has(...)</code> | [`needs=`](guides/commands.md#who-may-use-it), which hides the command and checks the person |
| <code>setContexts(...)</code>, <code>setNSFW(true)</code> | `guild_only=True`, `nsfw=True` |
| <code>interaction.appPermissions.has(...)</code> | [`checks=[hooks.BotNeeds(...)]`](guides/permissions-and-checks.md#ready-checks) |
| <code>member.roles.cache.has(ROLE_ID)</code>, <code>user.id === OWNER_ID</code> | `hooks.HasRole(ROLE_ID)`, `hooks.OnlyFor(YOUR_ID)`. Both stand in `checks=` |
| a <code>Collection</code> with cooldowns | [`checks=[hooks.Cooldown(1, seconds=5)]`](guides/permissions-and-checks.md#not-too-often) |
| the folder <code>commands/</code> | [`app.plugins.load_folder("features")`](guides/plugins.md) |
| commands in chat, with <code>message.content.startsWith("!")</code> | [`bot.Bot(prefix="!")`](guides/chat-commands.md). Then each slash command works there too |

### Answers

| discord.js | Phobos |
| --- | --- |
| <code>interaction.reply("Hi")</code>, <code>interaction.followUp("More")</code> | `await context.respond("Hi")`, as often as you want |
| <code>flags: MessageFlags.Ephemeral</code> | `private=True`, or `ephemeral=True` for the whole command |
| <code>interaction.deferReply()</code>, <code>interaction.deferUpdate()</code> | nothing. After 2 seconds, [Phobos tells Discord](guides/commands.md#answer) that the bot is thinking |
| <code>interaction.editReply(...)</code>, <code>interaction.update(...)</code> | `await context.update(...)`. After a click, it changes the message with the button. In a command, it changes your first answer |
| <code>interaction.deleteReply()</code> | `await context.delete()` |
| <code>withResponse: true</code>, <code>interaction.fetchReply()</code> | `answer = await context.respond(...)`, with `answer.edit(...)` and `answer.delete()`. For the message, write `await answer.fetch_message()` |
| <code>interaction.showModal(...)</code> | `await context.open_form(...)` |
| <code>interaction.user</code>, <code>interaction.member</code>, <code>interaction.message</code> | `context.user`, `context.member`, `context.message` |
| <code>interaction.guild</code>, <code>interaction.channel</code> | `await context.fetch_guild()`, `await context.fetch_channel()` |
| <code>interaction.locale</code> | `context.locale` |

### Messages

| discord.js | Phobos |
| --- | --- |
| <code>channel.send({ content: "Hi", embeds: [card] })</code> | `await channel.send("Hi", embeds=[card])` |
| <code>new EmbedBuilder()</code> with <code>setTitle</code>, <code>addFields</code> | [`layouts.Embed("Title", "Text", fields=[...])`](guides/layouts.md#an-embed), with everything in one call |
| <code>Colors.Red</code> | `layouts.Color.RED`, or a number such as `0xE74C3C` |
| <code>new AttachmentBuilder("cat.png")</code> | [`layouts.File.from_path("cat.png")`](guides/layouts.md#files-and-pictures) |
| <code>poll: { ... }</code> | [`layouts.Poll("Where?", ["Here", "There"])`](guides/layouts.md#a-poll) |
| <code>allowedMentions</code> | [`mentions=layouts.Mentions(...)`](guides/layouts.md#whom-a-message-pings) |
| <code>MessageFlags.SuppressNotifications</code>, <code>MessageFlags.SuppressEmbeds</code> | `silent=True`, `previews=False` |
| <code>message.reply("Hi")</code>, <code>message.react("👍")</code> | `await event.reply("Hi")`, `await event.react("👍")` |
| <code>message.createdAt</code> | `message.created_at` |
| <code>channel.messages.fetch({ limit: 50 })</code> | `channel.history(most=50)` with `async for` |
| <code>channel.bulkDelete(50)</code> | `await channel.purge(50)` |
| <code>channel.sendTyping()</code> | `async with channel.typing():` |
| <code>time(date)</code>, <code>codeBlock(...)</code>, <code>escapeMarkdown(...)</code> | [`markdown.time(...)`][phobos.markdown.time], [`markdown.code_block(...)`][phobos.markdown.code_block], [`markdown.escape(...)`][phobos.markdown.escape] |
| <code>ContainerBuilder</code>, <code>TextDisplayBuilder</code>, <code>SectionBuilder</code> | [`layouts.box`, `layouts.text`, `layouts.section`](guides/layouts.md#a-layout) |
| <code>new WebhookClient({ url })</code> | [`restful.WebhookClient(...)`](guides/webhooks.md) |

### Buttons, menus and forms

| discord.js | Phobos |
| --- | --- |
| <code>new ButtonBuilder()</code> | [`@app.button("yes", "Yes")`](guides/components.md#a-button) above the function that answers, and `yes.build()` in the message |
| <code>setURL(...)</code> of a button | `layouts.link("Our website", "https://example.com")` |
| <code>new ActionRowBuilder()</code> | nothing. Write `components=[yes.build(), no.build()]`, or `layouts.row(...)` if you want to choose the rows |
| <code>setCustomId("vote:7")</code> and <code>split(":")</code> | [the state of the button](guides/components.md#a-button-that-remembers) |
| <code>createMessageComponentCollector</code>, <code>awaitMessageComponent</code> | nothing. The button works as long as the message exists, also after a restart |
| <code>filter: (click) => click.user.id === user.id</code> | `yes.build(only_for=context.user)` |
| <code>StringSelectMenuBuilder</code>, <code>UserSelectMenuBuilder</code> and others | [`@app.menu("color", "Pick a color", choices=[...])`](guides/components.md#a-menu). For people, write `list[models.User]` as the type |
| <code>ModalBuilder</code>, <code>TextInputBuilder</code> | [`@app.form(...)`](guides/components.md#a-form) with `components.TextField` |
| <code>fields.getTextInputValue("name")</code> | a parameter `name: str` |
| <code>setValue(...)</code> of a text field | `build(filled={"name": "Ada"})` |

### Servers, members and roles

| discord.js | Phobos |
| --- | --- |
| <code>client.guilds.cache.get(...)</code>, <code>client.channels.cache.get(...)</code> | `app.cache.guilds.get(...)`, `app.cache.channels.get(...)`, if the bot [has a cache](#nothing-is-remembered) |
| <code>client.users.fetch(...)</code> | `await app.rest.get_user(...)` |
| <code>guild.members.fetch(userId)</code> | `await guild.fetch_member(user_id)` |
| <code>guild.channels.create(...)</code>, <code>guild.roles.create(...)</code> | `await guild.create_channel(name="news")`, `await guild.create_role(name="Pilots")` |
| <code>member.roles.add(...)</code>, <code>member.roles.cache.has(...)</code> | `await member.add_role(...)`, `member.has_role(...)` |
| <code>member.kick(reason)</code>, <code>member.ban({ reason })</code> | `await member.kick(reason=...)`, `await member.ban(reason=...)` |
| <code>member.timeout(60_000)</code> | `await member.timeout(datetime.timedelta(minutes=1))` |
| <code>member.roles.highest.comparePositionTo(...)</code>, <code>member.manageable</code> | [`await context.check_rank(member)`](guides/permissions-and-checks.md#who-stands-above-whom) in a command, or `guild.outranks(one, other)` |
| <code>member.permissionsIn(channel)</code> | `await member.fetch_channel_permissions(channel)` |
| <code>channel.permissionOverwrites.edit(...)</code> | `await channel.change_permissions(role, deny=...)` |
| <code>user.displayAvatarURL()</code>, <code>user.username</code> | `user.avatar_url`, `user.username` |
| <code>user.send("Hi")</code>, <code>user.toString()</code> | `await user.send("Hi")`, `user.mention` |
| <code>DiscordAPIError</code>, <code>error.code</code> | [`errors.HTTPError`](guides/rest.md#when-discord-says-no), with `ForbiddenError` and `NotFoundError` |
| <code>joinVoiceChannel(...)</code>, <code>createAudioPlayer()</code> | [`async with app.join_call(channel) as call:`][phobos.bot.Bot.join_call] |
| <code>createAudioResource("song.mp3")</code> | `await call.play(audio.open_file("song.mp3"))`. For a queue, there is [`voice.Player`][phobos.voice.Player] |

[Moderation](guides/moderation.md) shows many of these in one plugin.

## The differences that bite

The first ones are the worst, because no person sees them. Everything looks fine, but the bot does the wrong thing.

### Without `await`, nothing happens

In JavaScript, <code>message.react("👍")</code> also runs without <code>await</code>. In Python, it does not even begin. The terminal only says `RuntimeWarning: coroutine 'MessageActions.react' was never awaited`. So write `await` in front of everything that asks Discord. If something should run beside the rest, give it to `app.spawn(...)`.

There is a second trap: `time.sleep(5)` stops the whole bot. Write `await asyncio.sleep(5)`.

### An ID is a number

In discord.js, an ID is a text. In Phobos, it is a number. `context.user.id == "1100000000000000000"` is always false, and nothing tells you. Write IDs without quotes. If one comes from a file or a database as text, make a number of it with `int(...)`.

### A check can let people in by accident

A check in Phobos refuses with an error, or with `return False`. `None` lets people **in**, because a function without `return` gives that. So this one opens in a direct message, where `context.member` is `None`:

```python
STAFF_ID = 1100000000000000000  # The ID of a role.


async def wrong(context: bot.Context) -> object:
    return context.member and context.member.has_role(STAFF_ID)


async def right(context: bot.Context) -> None:
    if context.member is None or not context.member.has_role(STAFF_ID):
        raise errors.CheckFailedError("Only the staff may do that.")
```

For a permission or a role, take [a ready check](guides/permissions-and-checks.md#ready-checks).

### The first start replaces your commands

Phobos uploads all commands in one list, and this list takes the place of the old one. So when you start your new bot with the token of the old one, the commands that you have not written again yet are gone. [Try the new bot with a second app](#1-make-a-second-app).

Commands that you gave to a single server with <code>Routes.applicationGuildCommands(...)</code> stay there. People then see a command twice. This function takes them away. Call it once in [`prepare`](guides/bot.md#do-something-before-it-connects):

```python
SERVER_ID = 1100000000000000000  # The server that has the old commands.


async def remove_old_commands() -> None:
    application = await app.rest.get_current_application()
    await app.rest.bulk_overwrite_guild_application_commands(
        application.id, SERVER_ID, commands=[]
    )
```

### An edit replaces the whole message

In discord.js, <code>message.edit("Done")</code> changes the text, and the embeds and buttons stay. In Phobos, the message looks exactly like the new one after `edit` and `update`. What you leave out is gone. That is handy for buttons, because `context.update("Done.")` also takes them away. [Change a message](guides/layouts.md#change-a-message) shows how to keep the rest.

### Buttons do not end

A collector ends after its <code>time</code>, and it dies with the program. A button of Phobos works as long as its message exists, and everybody can click it. So decide who may do that: `only_for=` for one person, or `needs=` and `checks=` of the button, as for a command. If it should end, [put an end into its state](guides/components.md#a-button-that-remembers).

### `GuildCreate` comes for every server

In discord.js, <code>Events.GuildCreate</code> means that the bot is in a new server. In Phobos, it comes for **every** server at each start. If you send a greeting there, all servers get it again after every restart. Look at `event.is_new` first:

```python
@app.listen()
async def say_hello(event: events.GuildCreate) -> None:
    if event.is_new and event.system_channel_id is not None:
        await app.rest.send_message(event.system_channel_id, "Hello!")
```

In the same way, `events.GuildDelete` also comes when Discord has a problem. Look at `event.is_outage` before you delete the data of a server.

### Nothing is remembered

discord.js remembers servers, channels, roles and the last 200 messages of each channel. A bot of Phobos remembers nothing, until you [give it a cache](guides/cache.md):

```python
app = bot.Bot(cache=cache.Cache(messages=1000, voice_states=True))
```

Many bots need none, because an ID is enough: `await app.rest.send_message(channel_id, "Hi")`. That is why `event.guild_id` is there, but no <code>message.guild</code>. If you need the server, write `await event.fetch_guild()`.

### Times are seconds

`seconds=60` is a minute. For longer times, there are `minutes=` and `hours=`, or a `datetime.timedelta`. There are no milliseconds.

### Roles and @everyone get no ping

In discord.js, a message pings whatever stands in it, as long as you do not set <code>allowedMentions</code>. A message of Phobos pings only people. If you want to ping a role, [name it](guides/layouts.md#whom-a-message-pings).

### An empty list is false

In JavaScript, <code>if ([])</code> is true. In Python, an empty list, an empty text and `0` count as false. That is short for "is there something", but wrong for "did somebody enter a number". For that, write `if number is not None:`.

## What Phobos does not have

discord.js can do all this, and Phobos cannot, or you have to write it yourself:

- **Commands**
    - No commands for only some servers, except [by hand](guides/commands.md#when-discord-gets-your-commands).
    - No option for "a person or a role", as <code>addMentionableOption</code> makes one.
    - No <code>setNameLocalizations</code>. You can write other languages into [`to_model`](guides/commands.md#who-may-use-it).
- **Messages and forms**
    - No <code>message.forward(...)</code>.
    - The answers of a poll have no emojis.
    - A form has no menus for people, roles or channels.
- **The cache**
    - No <code>sweepers</code>. The number of messages is the only limit.
    - No presences and no invites.
- **Sharding**
    - No program that starts others, as <code>ShardingManager</code> does, and no <code>broadcastEval</code>.
    - No <code>shards: "auto"</code>. [A few lines](guides/sharding.md#let-discord-choose-the-number) do it.
- **Voice**
    - Only files. <code>createAudioResource</code> can also play a stream from the internet.
    - No player for several channels at once.

Then there is something that no table shows. Many bots have used discord.js for years, and for most questions, somebody has written down the answer. Phobos is new.

In the other direction, Phobos has things that discord.js does not: before it connects, it [looks at your whole bot](guides/errors-and-logging.md#mistakes-before-the-start) and names what cannot work, it can [test a command](guides/testing.md) without Discord, and it can [load one feature again](guides/plugins.md#change-the-code-while-the-bot-runs) while the bot runs.

## Move your bot, step by step

Do not change your old bot. Write the new one beside it, one feature after the other, and switch when it can do everything that you need.

### 1. Make a second app

In the [Developer Portal](https://discord.com/developers/applications), make a new app with a token of its own, and invite it into a server where you can try things. [Your first bot](tutorial/first-bot.md#3-create-the-app) shows each click. If your bot needs a privileged intent, turn it on for the new app too.

Do not try the new bot with the old token. The first start [replaces your commands](#the-first-start-replaces-your-commands), and if both programs run, both react to each message.

### 2. Make a new project

[Install uv](tutorial/first-bot.md#1-install-uv). It also brings Python. Make a new folder with `uv init`, and add Phobos there:

--8<-- "install.md"

### 3. Start with an empty bot

```python title="bot.py"
from phobos import bot
from phobos import intents

app = bot.Bot(intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT)


async def prepare() -> None:
    await app.plugins.load_folder("features")


app.run(prepare)
```

Leave out `intents=` if you do not read messages. What your bot does before <code>client.login</code>, such as opening a database, goes into `prepare`. `features` is a folder beside `bot.py`. An empty folder is an error, so start the bot after the next step.

### 4. Move one file after the other

Start with a small one. This command asks before it deletes something:

=== "discord.js"

    ```javascript title="commands/reset.js"
    const {
      ActionRowBuilder,
      ButtonBuilder,
      ButtonStyle,
      SlashCommandBuilder,
    } = require("discord.js");
    const scores = require("../scores.js");

    module.exports = {
      data: new SlashCommandBuilder()
        .setName("reset")
        .setDescription("Delete your score"),

      async execute(interaction) {
        const row = new ActionRowBuilder().addComponents(
          new ButtonBuilder()
            .setCustomId("reset")
            .setLabel("Delete")
            .setStyle(ButtonStyle.Danger),
        );
        const response = await interaction.reply({
          content: "Are you sure?",
          components: [row],
          withResponse: true,
        });
        try {
          const click = await response.resource.message.awaitMessageComponent({
            filter: (other) => other.user.id === interaction.user.id,
            time: 60_000,
          });
          scores.delete(click.user.id);
          await click.update({ content: "It is gone.", components: [] });
        } catch {
          await interaction.editReply({ content: "Too late.", components: [] });
        }
      },
    };
    ```

=== "Phobos"

    ```python title="features/reset.py"
    from phobos import models
    from phobos import plugins

    plugin = plugins.Plugin("reset")
    scores: dict[int, int] = {}


    @plugin.button("reset", "Delete", style=models.ButtonStyle.DANGER)
    async def confirm(context: plugins.Context) -> None:
        scores.pop(context.user.id, None)
        await context.update("It is gone.")


    @plugin.command()
    async def reset(context: plugins.Context) -> None:
        """Delete your score."""
        button = confirm.build(only_for=context.user)
        await context.respond("Are you sure?", components=[button])
    ```

`load_folder` finds the variable `plugin`, so there is no list of files to keep. The command does not wait for the click. When somebody clicks, Phobos calls `confirm`, also after a restart.

For each file, look at these things:

1. Every call that asks Discord has `await` in front of it.
2. Every ID is a number and has no quotes.
3. Every option has a type, and every command has a line in `"""`.
4. Every check: no way through it may [return nothing](#a-check-can-let-people-in-by-accident) by accident.
5. Every `edit` names everything that should stay.
6. Every button says who may click it.

### 5. Write tests

With Phobos, a test runs a command without Discord and without a token. Begin with the commands that not everybody may use:

```python
P = permissions.Permissions


@commands.command(needs=P.MANAGE_MESSAGES)
async def secrets(context: bot.Context) -> None:
    """Show what only moderators may see."""
    await context.respond("Here they are.", private=True)


async def test_a_stranger_gets_nothing() -> None:
    answers = await testing.run(secrets)

    assert answers[0].content == "You need these permissions: Manage Messages."
```

[Testing](guides/testing.md) shows how to start it. Let mypy or pyright read the program too, as TypeScript does it for you: they find a missing `await`, an ID in quotes and most wrong names.

### 6. Switch

1. Stop the old bot, and make sure that it does not start again by itself.
2. Did you give commands to a single server? Then [take them away](#the-first-start-replaces-your-commands) at the first start.
3. Start the new bot with the old token.
4. Send the messages with buttons again, and delete the old ones. Phobos cannot know the buttons of discord.js. If somebody clicks one, the bot does nothing, and the log says `Someone used a button or a form that is not from Phobos.`

If something goes wrong, stop the new bot, upload the old commands again, and start the old one.

--8<-- "help.md"

## Next

- [Your first bot](tutorial/first-bot.md): the tutorial starts from zero, also with Python
- [Buttons, menus and forms](guides/components.md): the part that differs most
- [Moderation](guides/moderation.md): a whole plugin, with its tests
- [Security](guides/security.md): what a bot must not do by accident
