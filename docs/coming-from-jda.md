# Coming from JDA

This page is for people who have written a bot in Java or Kotlin with JDA. It shows the same bot in both libraries, says what each thing is called in Phobos, and warns you about the differences that you do not see at once.

--8<-- "state.md"

JDA is older, and it can do some things that Phobos cannot. Read [what is missing](#what-phobos-does-not-have) before you move a bot that people need. All names of JDA on this page are from version 6.8.0.

## The same bot twice

This bot answers `/roll`, and it reacts to every message that has the word "dice" in it:

=== "JDA"

    ```java title="DiceBot.java"
    import java.util.concurrent.ThreadLocalRandom;

    import net.dv8tion.jda.api.JDA;
    import net.dv8tion.jda.api.JDABuilder;
    import net.dv8tion.jda.api.entities.emoji.Emoji;
    import net.dv8tion.jda.api.events.interaction.command.SlashCommandInteractionEvent;
    import net.dv8tion.jda.api.events.message.MessageReceivedEvent;
    import net.dv8tion.jda.api.hooks.ListenerAdapter;
    import net.dv8tion.jda.api.interactions.commands.OptionMapping;
    import net.dv8tion.jda.api.interactions.commands.OptionType;
    import net.dv8tion.jda.api.interactions.commands.build.Commands;
    import net.dv8tion.jda.api.interactions.commands.build.OptionData;
    import net.dv8tion.jda.api.requests.GatewayIntent;

    public class DiceBot extends ListenerAdapter {
        public static void main(String[] arguments) {
            JDA jda = JDABuilder.createDefault(System.getenv("DISCORD_TOKEN"))
                    .enableIntents(GatewayIntent.MESSAGE_CONTENT)
                    .addEventListeners(new DiceBot())
                    .build();
            OptionData sides = new OptionData(
                    OptionType.INTEGER, "sides", "How many sides")
                    .setRequiredRange(2, 100);
            jda.updateCommands()
                    .addCommands(Commands.slash("roll", "Roll a die")
                            .addOptions(sides))
                    .queue();
        }

        @Override
        public void onSlashCommandInteraction(SlashCommandInteractionEvent event) {
            if (!event.getName().equals("roll")) {
                return;
            }
            int sides = event.getOption("sides", 6, OptionMapping::getAsInt);
            int number = ThreadLocalRandom.current().nextInt(sides) + 1;
            event.reply("You rolled " + number + ".").queue();
        }

        @Override
        public void onMessageReceived(MessageReceivedEvent event) {
            boolean isBot = event.getAuthor().isBot();
            if (!isBot && event.getMessage().getContentRaw().contains("dice")) {
                event.getMessage().addReaction(Emoji.fromUnicode("🎲")).queue();
            }
        }
    }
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

Five things are different:

- **The function is the command.** Its name, its parameters and the text in `"""` become what Discord shows. There is no builder, and nothing to compare with <code>getName()</code>.
- **The type says which event it is.** The function can have any name.
- **`await` stands in the place of <code>queue()</code>.** There is [no other way to run a call](#without-await-nothing-happens).
- **You need no class.** If you like one, [a command](guides/commands.md#the-smallest-command), [a listener](guides/events.md#choose-your-style) and [a plugin](guides/plugins.md#a-function-or-a-class) can be classes too.
- **`app.run()` is the last line.** It waits until the bot ends, so nothing below it runs. It reads the token from `DISCORD_TOKEN`.

## A little Python

[The tutorial](tutorial/first-bot.md) starts from zero. This is what you look for first:

| Java | Python |
| --- | --- |
| Gradle or Maven, <code>build.gradle</code> | `uv add`, `pyproject.toml` |
| <code>import net.dv8tion.jda.api.JDA;</code> | `from phobos import bot`, and then `bot.Bot`. Import the part, not the class |
| <code>new Roll()</code>, <code>this.count</code> | `Roll()`, `self.count`. Each method has `self` as its first parameter |
| <code>null</code>, <code>Optional</code> | `None`. Ask with `is None` |
| <code>user.getName()</code>, <code>getIdLong()</code> | `user.username`, `user.id`. There are no getters |
| <code>one.equals(two)</code> | `one == two` |
| several methods with the same name | names in the call: `respond("Hi", private=True)` |
| <code>try</code> and <code>catch</code> | `try:` and `except errors.ForbiddenError:` |
| <code>stream().filter(...).toList()</code> | `[role for role in roles if role.hoist]` |
| threads, <code>ExecutorService</code> | `async def` and `await`. All your functions share one thread |
| <code>javac</code> finds a wrong type | [mypy or pyright](guides/typing.md) finds it, but only if you start them |

## What is it called in Phobos?

In each table, JDA is on the left. If there is nothing on the right that does the same, the table says what to do instead.

### The bot

| JDA | Phobos |
| --- | --- |
| <code>JDABuilder.createDefault(token)</code>, <code>createLight(token)</code> | [`bot.Bot()`](guides/bot.md). If the token is not in `DISCORD_TOKEN`, write `bot.Bot(token)` |
| <code>build()</code> | `app.run()` as the last line |
| <code>awaitReady()</code>, <code>ReadyEvent</code> | [`bot.Started`][phobos.bot.Started]. Work before the start goes into [`app.run(prepare)`](guides/bot.md#do-something-before-it-connects) |
| <code>enableIntents(GatewayIntent.MESSAGE_CONTENT)</code> | `intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT` |
| <code>setActivity(Activity.playing("chess"))</code> | [`bot.Bot(presence=gateway.playing("chess"))`](guides/bot.md#show-what-the-bot-is-doing), and later `app.gateway.update_presence(...)` |
| <code>setMemberCachePolicy(...)</code>, <code>enableCache(CacheFlag.VOICE_STATE)</code> | [`cache=cache.Cache(members=True, voice_states=True)`](guides/cache.md) |
| <code>getSelfUser()</code>, <code>getGatewayPing()</code> | `app.me`, `app.latency` in seconds |
| <code>shutdown()</code> | [`app.stop()`](guides/bot.md#stop-it), without `await` |
| <code>ShardManager</code> | [`sharding.ShardedGateway`](guides/sharding.md) |

### Rest actions

| JDA | Phobos |
| --- | --- |
| <code>action.queue()</code>, <code>action.complete()</code> | `await` in front of the call |
| <code>action.submit()</code> | `app.spawn(...)`, for work that runs beside the rest |
| <code>flatMap(...)</code>, <code>queue(success)</code> | the next line. The result of `await` is what Discord has sent back |
| <code>RestAction.allOf(...)</code> | `await asyncio.gather(...)` |
| <code>queueAfter(1, TimeUnit.HOURS)</code>, <code>delay(...)</code> | `app.spawn(work(), after=3600)`, or `await asyncio.sleep(...)` |
| <code>reason("Spam")</code> | `reason="Spam"` in the call |
| <code>ErrorHandler</code>, <code>ErrorResponseException</code> | `try:` with [`errors.HTTPError`](guides/rest.md#when-discord-says-no), `errors.ForbiddenError` or `errors.NotFoundError` |
| <code>InsufficientPermissionException</code>, <code>HierarchyException</code> | `errors.ForbiddenError`. Phobos does not look first, Discord says it |

### Events

An event has [the name that Discord gives it](guides/events.md). For one class with many methods, extend [`listeners.NamedListener`][phobos.listeners.NamedListener] and call `app.add_listener(Greeter())`. Its methods have Discord's names too:

| JDA | Class in Phobos | Method of a `NamedListener` |
| --- | --- | --- |
| <code>onMessageReceived</code> | `events.MessageCreate` | `on_message_create` |
| <code>onMessageUpdate</code>, <code>onMessageDelete</code> | `events.MessageUpdate`, `events.MessageDelete` | `on_message_update`, `on_message_delete` |
| <code>onMessageReactionAdd</code> | `events.MessageReactionAdd` | `on_message_reaction_add` |
| <code>onGuildMemberJoin</code>, <code>onGuildMemberRemove</code> | `events.GuildMemberAdd`, `events.GuildMemberRemove` | `on_guild_member_add`, `on_guild_member_remove` |
| <code>onGuildMemberRoleAdd</code>, <code>onGuildMemberUpdate</code> | `events.GuildMemberUpdate` for both | `on_guild_member_update` |
| <code>onGuildBan</code> | `events.GuildBanAdd` | `on_guild_ban_add` |
| <code>onGuildReady</code>, <code>onGuildJoin</code> | `events.GuildCreate` for both. See [below](#guildcreate-comes-for-every-server) | `on_guild_create` |
| <code>onGuildLeave</code>, <code>onGuildUnavailable</code> | `events.GuildDelete` for both, with `event.is_outage` | `on_guild_delete` |
| <code>onGuildVoiceUpdate</code> | `events.VoiceStateUpdate` | `on_voice_state_update` |

Commands, buttons and forms need no event. For the old value of an update, ask the cache: [`app.cache.before(event)`](guides/cache.md#messages-and-what-was-there-before).

JDA cannot wait for one event, so many bots use an <code>EventWaiter</code> from another library. Here it is [`await app.wait_for(events.MessageCreate, author=context.user, seconds=60)`](guides/events.md#wait-for-the-next-event).

### Commands

| JDA | Phobos |
| --- | --- |
| <code>Commands.slash("roll", "Roll a die")</code> and <code>onSlashCommandInteraction</code> | [`@app.command()`](guides/commands.md) above a function |
| <code>updateCommands()</code>, <code>upsertCommand(...)</code> | nothing. [Phobos uploads](guides/commands.md#when-discord-gets-your-commands) after each start and each change |
| <code>addOption(OptionType.STRING, "song", "Which song")</code> | a parameter `song: Annotated[str, "Which song"]` |
| <code>getOption("song").getAsString()</code> | the parameter `song` |
| <code>OptionType.USER</code>, <code>getAsMember()</code>, <code>getAsUser()</code> | `models.Member`, or `models.User` for people who are not in the server |
| <code>OptionType.CHANNEL</code>, <code>OptionType.ROLE</code>, <code>OptionType.ATTACHMENT</code> | `models.Channel`, `models.Role`, `models.Attachment` |
| the last argument <code>true</code>, <code>setRequired(true)</code> | nothing. An option without a default is required. With `= None`, people can leave it out |
| <code>setRequiredRange(0, 7)</code>, <code>setMaxLength(...)</code> | [`commands.integer("...", min_value=0, max_value=7)`](guides/commands.md#set-limits) and others |
| <code>addChoice(...)</code> | [`Literal["tea", "coffee"]`, or `choices=`](guides/commands.md#offer-choices) |
| <code>onCommandAutoCompleteInteraction</code>, <code>replyChoices(...)</code> | [`@play.suggests("song")`](guides/commands.md#suggest-while-someone-types) |
| <code>SubcommandData</code> | [`music = app.group("music", "...")`](guides/commands.md#put-commands-into-a-group), and `@music.command()` |
| <code>Commands.user("...")</code>, <code>Commands.message("...")</code> | [`@app.user_command("...")`, `@app.message_command("...")`](guides/commands.md#a-right-click) |
| <code>DefaultMemberPermissions.enabledFor(...)</code>, <code>getMember().hasPermission(...)</code> | [`needs=`](guides/commands.md#who-may-use-it), which hides the command and checks the person |
| <code>getSelfMember().hasPermission(...)</code> | [`checks=[hooks.BotNeeds(...)]`](guides/permissions-and-checks.md#ready-checks) |
| <code>getMember().canInteract(member)</code> | [`await context.check_rank(member)`](guides/permissions-and-checks.md#who-stands-above-whom), which refuses the person |
| <code>setContexts(InteractionContextType.GUILD)</code>, <code>setNSFW(true)</code> | `guild_only=True`, `nsfw=True` |

### Answers

| JDA | Phobos |
| --- | --- |
| <code>event.reply("Hi").queue()</code>, <code>getHook().sendMessage("More")</code> | `await context.respond("Hi")`, as often as you want |
| <code>setEphemeral(true)</code> | `private=True`, or `ephemeral=True` for the whole command |
| <code>deferReply()</code>, <code>deferEdit()</code> | nothing. After 2 seconds, [Phobos tells Discord](guides/commands.md#answer) that the bot is thinking |
| <code>getHook().editOriginal(...)</code>, <code>event.editMessage(...)</code> | `await context.update(...)`. After a click, it changes the message with the button. In a command, it changes your first answer |
| <code>getHook().deleteOriginal()</code> | `await context.delete()` |
| <code>getHook().retrieveOriginal()</code> | `answer = await context.respond(...)`, and then `await answer.fetch_message()` |
| <code>event.replyModal(...)</code> | `await context.open_form(...)` |
| <code>event.getUser()</code>, <code>event.getMember()</code> | `context.user`, `context.member` |
| <code>event.getGuild()</code>, <code>event.getChannel()</code> | `await context.fetch_guild()`, `await context.fetch_channel()` |

### Messages

| JDA | Phobos |
| --- | --- |
| <code>channel.sendMessage("Hi")</code>, <code>channel.sendMessageEmbeds(card)</code> | `await channel.send("Hi")`, `await channel.send(card)` |
| <code>EmbedBuilder</code> with <code>setTitle</code>, <code>addField</code> | [`layouts.Embed("Title", "Text", fields=[...])`](guides/layouts.md#an-embed), with everything in one call |
| <code>MessageCreateBuilder</code> | [`layouts.Message(...)`](guides/layouts.md), or only the words `embeds=`, `files=` and `components=` in the call |
| <code>FileUpload.fromData(file)</code> | [`layouts.File.from_path("cat.png")`](guides/layouts.md#files-and-pictures) |
| <code>setAllowedMentions(...)</code> | [`mentions=layouts.Mentions(...)`](guides/layouts.md#whom-a-message-pings) |
| <code>setSuppressedNotifications(true)</code>, <code>setSuppressEmbeds(true)</code> | `silent=True`, `previews=False` |
| <code>getContentRaw()</code> | `event.content` |
| <code>message.reply("Hi")</code>, <code>message.addReaction(...)</code> | `await event.reply("Hi")`, `await event.react("👍")` |
| <code>getIterableHistory()</code> | `channel.history(most=100)` with `async for` |
| <code>purgeMessages(...)</code> | `await channel.purge(50)` |
| <code>sendTyping()</code> | `async with channel.typing():` |
| <code>TimeFormat.RELATIVE.format(...)</code>, <code>MarkdownSanitizer.escape(...)</code> | [`markdown.time(..., "relative")`][phobos.markdown.time], [`markdown.escape(...)`][phobos.markdown.escape] |
| <code>Container.of(...)</code>, <code>TextDisplay.of(...)</code>, <code>Section.of(...)</code> | [`layouts.box`, `layouts.text`, `layouts.section`](guides/layouts.md#a-layout) |

### Buttons, menus and forms

| JDA | Phobos |
| --- | --- |
| <code>Button.primary("yes", "Yes")</code> and <code>onButtonInteraction</code> | [`@app.button("yes", "Yes")`](guides/components.md#a-button) above the function that answers, and `yes.build()` in the message |
| <code>Button.link(url, "Our website")</code> | `layouts.link("Our website", "https://example.com")` |
| <code>ActionRow.of(...)</code> | nothing. Write `components=[yes.build(), no.build()]`, or `layouts.row(...)` if you want to choose the rows |
| data in the ID, and <code>getComponentId().split(":")</code> | [the state of the button](guides/components.md#a-button-that-remembers) |
| the ID of the person in the ID of the button | `yes.build(only_for=context.user)` |
| <code>StringSelectMenu</code>, <code>EntitySelectMenu</code> | [`@app.menu("color", "Pick a color", choices=[...])`](guides/components.md#a-menu). For people, write `list[models.User]` as the type |
| <code>Modal</code>, <code>TextInput</code>, <code>onModalInteraction</code> | [`@app.form(...)`](guides/components.md#a-form) with `components.TextField` |
| <code>event.getValue("name").getAsString()</code> | a parameter `name: str` |
| <code>TextInput.Builder</code> with <code>setValue(...)</code> | `build(filled={"name": "Ada"})` |

### Servers, members and roles

| JDA | Phobos |
| --- | --- |
| <code>jda.getGuildById(...)</code>, <code>jda.getTextChannelById(...)</code> | `app.cache.guilds.get(...)`, `app.cache.channels.get(...)`, if the bot [has a cache](#nothing-is-remembered) |
| <code>jda.retrieveUserById(...)</code>, <code>guild.retrieveMemberById(...)</code> | `await app.rest.get_user(...)`, `await guild.fetch_member(...)` |
| <code>guild.loadMembers()</code> | `guild.fetch_members()` with `async for` |
| <code>guild.getRolesByName("Pilots", true)</code> | [`models.find(guild.roles, name="Pilots")`][phobos.models.find]. It returns one role or `None`, and big letters count |
| <code>guild.createTextChannel("news")</code>, <code>guild.createRole()</code> | `await guild.create_channel(name="news")`, `await guild.create_role(name="Pilots")` |
| <code>role.getManager().setName(...)</code> | `await role.edit(name="...")` |
| <code>guild.addRoleToMember(member, role)</code>, <code>member.getRoles()</code> | `await member.add_role(role)`, `member.has_role(role)` |
| <code>member.kick()</code>, <code>member.timeoutFor(...)</code>, <code>member.ban(...)</code> | `await member.kick()`, `await member.timeout(...)`, `await member.ban()`. [Moderation](guides/moderation.md) has the whole commands |
| <code>member.hasPermission(channel, ...)</code> | `(await member.fetch_channel_permissions(channel)).allows(...)` |
| <code>upsertPermissionOverride(role)</code> | `await channel.change_permissions(role, deny=...)` |
| <code>getEffectiveName()</code>, <code>getAsMention()</code>, <code>getTimeCreated()</code> | `member.display_name`, `member.mention`, `member.created_at` |
| <code>openPrivateChannel()</code> and <code>sendMessage</code> | `await user.send("Hi")` |
| <code>getAudioManager().openAudioConnection(channel)</code> | [`async with app.join_call(channel) as call:`][phobos.bot.Bot.join_call] |
| <code>AudioSendHandler</code>, <code>AudioReceiveHandler</code> | [`await call.play(...)`](guides/voice.md#play-a-song), [`async for packet in call`](guides/voice.md#hear-the-others) |

## The differences that bite

The first ones are the worst, because no person sees them. Everything looks fine, but the bot does the wrong thing.

### Without `await`, nothing happens

A <code>RestAction</code> without <code>queue()</code> does nothing, and a call without `await` does nothing either. The terminal only says `RuntimeWarning: coroutine 'MessageActions.react' was never awaited`. Mypy and pyright find it before you start the bot.

### Nothing may block

JDA has several threads, and <code>complete()</code> or <code>Thread.sleep(...)</code> stops only one of them. In Phobos, all your functions share one thread. `time.sleep(5)` or a slow calculation stops the whole bot, also the connection. Write `await asyncio.sleep(5)`, and give slow work without `await` to `await asyncio.to_thread(work)`.

### Events overtake each other

If you do not change anything, JDA calls your listeners one after the other, and the next event waits until the last one has returned. In Phobos, each call of a function has a task of its own. While one waits at an `await`, the next event is already running. So between two lines with `await`, somebody else may have changed your data. Read it again, or put an `asyncio.Lock()` around it.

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

### An ID is a number

There is no <code>getId()</code> beside <code>getIdLong()</code>. An ID is always a number, and `user.id == "1100000000000000000"` is always false. Write IDs without quotes. If one comes from a file as text, make a number of it with `int(...)`.

### `GuildCreate` comes for every server

JDA has <code>onGuildReady</code> for the servers that the bot is in already, and <code>onGuildJoin</code> for a new one. Phobos has only `events.GuildCreate`. It comes for **every** server at each start. If you send a greeting there, all servers get it again after every restart. Look at `event.is_new` first:

```python
@app.listen()
async def say_hello(event: events.GuildCreate) -> None:
    if event.is_new and event.system_channel_id is not None:
        await app.rest.send_message(event.system_channel_id, "Hello!")
```

In the same way, `events.GuildDelete` also comes when Discord has a problem. Look at `event.is_outage` before you delete the data of a server.

### Nothing is remembered

<code>createDefault</code> remembers servers, channels, roles and the people in voice channels. A bot of Phobos remembers nothing, until you [give it a cache](guides/cache.md):

```python
app = bot.Bot(cache=cache.Cache(messages=1000, voice_states=True))
```

Many bots need none, because an ID is enough: `await app.rest.send_message(channel_id, "Hi")`. That is why `event.guild_id` is there, but no <code>getGuild()</code>. If you need the server, write `await event.fetch_guild()`.

### An object does not change

In JDA, a <code>Member</code> from the cache shows how the person is now. A model in Phobos stays as it was when it came from Discord. So a `member` that you keep does not notice when somebody takes away one of their roles. Keep the ID, and ask again when you need it.

### An edit replaces the whole message

In JDA, <code>editMessage("Done")</code> changes the text, and the embeds and buttons stay, unless you write <code>setReplace(true)</code>. In Phobos, it is always as with <code>setReplace(true)</code>. What you leave out is gone. That is handy for buttons, because `context.update("Done.")` also takes them away. [Change a message](guides/layouts.md#change-a-message) shows how to keep the rest.

### Roles and @everyone get no ping

In JDA, a message pings whatever stands in it, as long as you do not set <code>setAllowedMentions</code>. A message of Phobos pings only people. If you want to ping a role, [name it](guides/layouts.md#whom-a-message-pings).

### Commands of a single server stay

Both libraries replace all commands of the bot when they upload. But Phobos does not touch what you gave to one server with <code>guild.updateCommands()</code>. People then see a command twice. This function takes them away. Call it once in [`prepare`](guides/bot.md#do-something-before-it-connects):

```python
SERVER_ID = 1100000000000000000  # The server that has the old commands.


async def remove_old_commands() -> None:
    application = await app.rest.get_current_application()
    await app.rest.bulk_overwrite_guild_application_commands(
        application.id, SERVER_ID, commands=[]
    )
```

## What Phobos does not have

JDA can do all this, and Phobos cannot, or you have to write it yourself:

- **Commands**
    - No commands for only some servers, except [by hand](guides/commands.md#when-discord-gets-your-commands).
    - No option for "a person or a role", as <code>OptionType.MENTIONABLE</code> is one.
    - No <code>LocalizationFunction</code>. You can write other languages into [`to_model`](guides/commands.md#who-may-use-it).
- **Messages and forms**
    - No <code>forwardTo(...)</code>.
    - The answers of a poll have no emojis.
    - A form has no menus for people, roles or channels.
- **The cache**
    - No rule for single members, as <code>MemberCachePolicy</code> has them. The cache keeps all members or none.
    - No presences, so nothing like <code>getOnlineStatus()</code>.
- **Sharding**
    - No bot that chooses the number of its shards by itself. [A few lines](guides/sharding.md#let-discord-choose-the-number) do it.
- **Voice**
    - Nothing that plays from the internet, as Lavaplayer can. `audio.open_file` opens files on your computer, or in memory.
    - No <code>handleCombinedAudio</code>. You get each person alone.

Then there is something that no table shows. Many bots have used JDA for years, and for most questions, somebody has written down the answer. Phobos is new.

In the other direction, Phobos has things that JDA does not: before it connects, it [looks at your whole bot](guides/errors-and-logging.md#mistakes-before-the-start) and names what cannot work, it can [test a command](guides/testing.md) without Discord, and it can [load one feature again](guides/plugins.md#change-the-code-while-the-bot-runs) while the bot runs.

## Move your bot, step by step

Do not change your old bot. Write the new one beside it, one feature after the other, and switch when it can do everything that you need.

### 1. Make a second app

In the [Developer Portal](https://discord.com/developers/applications), make a new app with a token of its own, and invite it into a server where you can try things. [Your first bot](tutorial/first-bot.md#3-create-the-app) shows each click. If your bot needs a privileged intent, turn it on for the new app too.

Do not try the new bot with the old token. The first start replaces your commands, and if both programs run, both react to each message.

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

Leave out `intents=` if you do not read messages. What your bot does before <code>build()</code>, such as opening a database, goes into `prepare`. A command gets the database [by its type](guides/shared-values.md). `features` is a folder beside `bot.py`. An empty folder is an error, so start the bot after the next step.

### 4. Move one listener after the other

Start with a small one. This command asks before it deletes something:

=== "JDA"

    ```java title="Reset.java"
    public class Reset extends ListenerAdapter {
        private final Map<Long, Integer> scores = new ConcurrentHashMap<>();

        @Override
        public void onSlashCommandInteraction(SlashCommandInteractionEvent event) {
            if (!event.getName().equals("reset")) {
                return;
            }
            String id = "reset:" + event.getUser().getId();
            event.reply("Are you sure?")
                    .addComponents(ActionRow.of(Button.danger(id, "Delete")))
                    .queue();
        }

        @Override
        public void onButtonInteraction(ButtonInteractionEvent event) {
            String id = "reset:" + event.getUser().getId();
            if (!event.getComponentId().equals(id)) {
                return;
            }
            scores.remove(event.getUser().getIdLong());
            event.editMessage("It is gone.").setReplace(true).queue();
        }
    }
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

`load_folder` finds the variable `plugin`, so there is no list of listeners to keep.

For each file, look at these things:

1. Every call that asks Discord has `await` in front of it.
2. Nothing blocks, such as a database without `async` or `time.sleep`.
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

[Testing](guides/testing.md) shows how to start it. Python has no compiler that looks at your types, so let [mypy or pyright](guides/typing.md) read the program too. They find a missing `await`, a wrong argument and most wrong names.

### 6. Switch

1. Stop the old bot, and make sure that it does not start again by itself.
2. Did you give commands to a single server? Then [take them away](#commands-of-a-single-server-stay) at the first start.
3. Start the new bot with the old token.
4. Send the messages with buttons again, and delete the old ones. Phobos cannot know the buttons of JDA. If somebody clicks one, the bot does nothing, and the log says `Someone used a button or a form that is not from Phobos.`

If something goes wrong, stop the new bot and start the old one. Its <code>updateCommands()</code> brings its commands back.

--8<-- "help.md"

## Next

- [Your first bot](tutorial/first-bot.md): the tutorial starts from zero, also with Python
- [Events](guides/events.md): what you can rely on
- [Moderation](guides/moderation.md): a whole plugin, with its tests
- [Security](guides/security.md): what a bot must not do by accident
