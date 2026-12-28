# Coming from hikari

This page is for people who have written a bot with hikari, alone or with Arc, Crescent, Lightbulb or Tanjun. It shows the same bot in all of them and in Phobos, says what each thing is called here, and warns you about the differences that you do not see at once.

--8<-- "state.md"

hikari is older, and it can do some things that Phobos cannot. Read [what is missing](#what-phobos-does-not-have) before you move a bot that people need.

hikari itself brings events, REST calls and a cache. For commands, for buttons and for sound, you add other libraries. In Phobos, all of this is in one package:

| You had | In Phobos, it is |
| --- | --- |
| hikari | `bot`, `gateway`, `restful`, `events`, `models`, `cache` |
| Arc, Crescent, Lightbulb, Tanjun | [`commands`](guides/commands.md), [`plugins`](guides/plugins.md), [`hooks`](guides/permissions-and-checks.md), [`tasks`](guides/timers.md) |
| Miru | [`components`](guides/components.md) |
| alluka, linkd | [`shared`](guides/shared-values.md) |
| Lavalink, with a library such as ongaku | [`voice` and `audio`](guides/voice.md), without a second server, but [not for songs from the internet](#what-phobos-does-not-have) |

??? note "The versions on this page"

    All names of the other libraries come from these versions: hikari 2.7.0, hikari-arc 2.3.2, hikari-crescent 1.4.0, hikari-lightbulb 3.2.7, hikari-tanjun 2.17.7 and hikari-miru 4.3.1. Lightbulb installs hikari 2.6. Tanjun cannot upload its commands with hikari 2.2.0 and newer, so its code ran with hikari 2.1.1.

## The same bot twice

This bot answers `/roll`, and it reacts to every message that has the word "dice" in it. Take the tab with your library. The other tabs on this page then follow:

=== "Arc"

    <!-- unchecked: This is hikari with Arc. -->

    ```python title="bot.py"
    import os
    import random

    import arc
    import hikari

    bot = hikari.GatewayBot(
        os.environ["DISCORD_TOKEN"],
        intents=hikari.Intents.ALL_UNPRIVILEGED | hikari.Intents.MESSAGE_CONTENT,
    )
    client = arc.GatewayClient(bot)


    @client.include
    @arc.slash_command("roll", "Roll a die")
    async def roll(
        ctx: arc.GatewayContext,
        sides: arc.Option[int, arc.IntParams("How many", min=2, max=100)] = 6,
    ) -> None:
        await ctx.respond(f"You rolled {random.randint(1, sides)}.")


    @bot.listen()
    async def notice(event: hikari.MessageCreateEvent) -> None:
        if event.is_human and "dice" in (event.content or ""):
            await event.message.add_reaction("\N{GAME DIE}")


    bot.run()
    ```

=== "Crescent"

    <!-- unchecked: This is hikari with Crescent. -->

    ```python title="bot.py"
    import os
    import random

    import crescent
    import hikari

    bot = hikari.GatewayBot(
        os.environ["DISCORD_TOKEN"],
        intents=hikari.Intents.ALL_UNPRIVILEGED | hikari.Intents.MESSAGE_CONTENT,
    )
    client = crescent.Client(bot)


    @client.include
    @crescent.command(name="roll", description="Roll a die")
    class Roll:
        sides = crescent.option(
            int, "How many", min_value=2, max_value=100, default=6
        )

        async def callback(self, ctx: crescent.Context) -> None:
            await ctx.respond(f"You rolled {random.randint(1, self.sides)}.")


    @bot.listen()
    async def notice(event: hikari.MessageCreateEvent) -> None:
        if event.is_human and "dice" in (event.content or ""):
            await event.message.add_reaction("\N{GAME DIE}")


    bot.run()
    ```

=== "Lightbulb"

    <!-- unchecked: This is hikari with Lightbulb. -->

    ```python title="bot.py"
    import os
    import random

    import hikari
    import lightbulb

    bot = hikari.GatewayBot(
        os.environ["DISCORD_TOKEN"],
        intents=hikari.Intents.ALL_UNPRIVILEGED | hikari.Intents.MESSAGE_CONTENT,
    )
    client = lightbulb.client_from_app(bot)
    bot.subscribe(hikari.StartingEvent, client.start)


    @client.register
    class Roll(lightbulb.SlashCommand, name="roll", description="Roll a die"):
        sides = lightbulb.integer(
            "sides", "How many", min_value=2, max_value=100, default=6
        )

        @lightbulb.invoke
        async def invoke(self, ctx: lightbulb.Context) -> None:
            await ctx.respond(f"You rolled {random.randint(1, self.sides)}.")


    @bot.listen()
    async def notice(event: hikari.MessageCreateEvent) -> None:
        if event.is_human and "dice" in (event.content or ""):
            await event.message.add_reaction("\N{GAME DIE}")


    bot.run()
    ```

=== "Tanjun"

    <!-- unchecked: This is hikari with Tanjun. -->

    ```python title="bot.py"
    import os
    import random
    from typing import Annotated

    import hikari
    import tanjun
    from tanjun import annotations

    bot = hikari.GatewayBot(
        os.environ["DISCORD_TOKEN"],
        intents=hikari.Intents.ALL_UNPRIVILEGED | hikari.Intents.MESSAGE_CONTENT,
    )
    client = tanjun.Client.from_gateway_bot(bot, declare_global_commands=True)
    component = tanjun.Component()


    @component.with_command
    @annotations.with_annotated_args
    @tanjun.as_slash_command("roll", "Roll a die")
    async def roll(
        ctx: tanjun.abc.SlashContext,
        sides: Annotated[
            annotations.Int, "How many", annotations.Min(2), annotations.Max(100)
        ] = 6,
    ) -> None:
        await ctx.respond(f"You rolled {random.randint(1, sides)}.")


    @component.with_listener()
    async def notice(event: hikari.MessageCreateEvent) -> None:
        if event.is_human and "dice" in (event.content or ""):
            await event.message.add_reaction("\N{GAME DIE}")


    client.add_component(component)
    bot.run()
    ```

And this is the bot in Phobos:

```python title="bot.py"
import os
import random
from typing import Annotated

from phobos import bot
from phobos import commands
from phobos import events
from phobos import intents
from phobos import interactions

app = bot.Bot(
    os.environ["DISCORD_TOKEN"],
    intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT,
)


@app.command()
async def roll(
    context: interactions.Context,
    sides: Annotated[
        int, commands.integer("How many", min_value=2, max_value=100)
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

Four things are different:

- **There is one object.** The bot also has the commands. You do not make a second client for them.
- **The docstring is the description** of the command, and the name of the function is its name. You can also write both: `@app.command("roll", "Roll a die")`.
- **The text of a message is never `None`.** Without the intent for it, it is empty.
- **The bot is called `app`.** The name `bot` is taken by the part of Phobos that has the class.

Do you like classes more? A command can be [a class](guides/commands.md#the-smallest-command) too, and it looks almost as in Crescent and Lightbulb.

## What is it called in Phobos?

In each table, hikari is on the left. If there is nothing on the right that does the same, the table says what to do instead.

### The bot

| hikari | Phobos |
| --- | --- |
| `hikari.GatewayBot(token)` | `bot.Bot(token)` |
| <code>bot.run()</code> | `app.run()` |
| <code>await bot.start()</code>, <code>await bot.join()</code> | `await app.start()`. It does both, so it returns only when the bot has ended |
| <code>await bot.close()</code> | [a signal, as with Ctrl+C](guides/bot.md#stop-it) |
| `hikari.RESTBot` | [`endpoint.InteractionEndpoint`](guides/http-endpoint.md), inside a web server of yours |
| `hikari.RESTApp` and <code>acquire(token, "Bot")</code> | [`restful.RESTClient(token)`](guides/rest.md#without-a-bot) with `async with` |
| `hikari.StartingEvent` | a function for [`app.run(prepare)`](guides/bot.md#do-something-before-it-connects) |
| `hikari.StartedEvent` | mostly nothing. `events.Ready` is near, but it can come again |
| `hikari.StoppingEvent` | [a `with` around `app.run()`](guides/shared-values.md#open-something-first-and-close-it-at-the-end), or [the scope of a plugin](guides/plugins.md#open-something-and-close-it-again) |
| <code>bot.get_me()</code> | `app.me` |
| <code>bot.update_presence(...)</code> | `app.gateway.update_presence(...)`, and [the presence for the start](guides/bot.md#show-what-the-bot-is-doing) |
| <code>bot.update_voice_state(...)</code> | [`app.gateway.update_voice_state(...)`](guides/voice.md) |
| <code>bot.cache</code> | [a `cache.Cache` that you add](#nothing-is-remembered) |
| <code>logs=</code>, <code>banner=</code> | the same names in `bot.Bot(...)`. The banner is only `True` or `False` |

### Events

In hikari, an event has a name that says what happened. In Phobos, it has [the name that Discord gives it](guides/events.md). So `TYPING_START` is `TypingStart`:

| hikari | Phobos |
| --- | --- |
| <code>@bot.listen()</code> | `@app.listen()`. The type of the parameter says which event it is |
| <code>@bot.listen(One, Two)</code> | [a common class](guides/events.md#several-events-in-one-function) such as `events.RoleEvent`, or `app.subscribe` once for each |
| <code>bot.subscribe(...)</code>, <code>bot.unsubscribe(...)</code> | `app.subscribe(...)`, which returns [a function that stops it](guides/events.md#stop-listening) |
| `hikari.MessageCreateEvent` | `events.MessageCreate` |
| `hikari.GuildMessageCreateEvent`, `hikari.DMMessageCreateEvent` | `events.MessageCreate`. Look at `event.guild_id`, which is `None` in a direct message |
| <code>event.message</code> of a new message, <code>event.member</code> of a new member | [the event itself](guides/events.md#what-is-in-an-event). A `MessageCreate` is the message, and a `GuildMemberAdd` is the member |
| `hikari.MessageUpdateEvent`, `hikari.MessageDeleteEvent` | `events.MessageUpdate`, `events.MessageDelete` |
| `hikari.GuildBulkMessageDeleteEvent` | `events.MessageDeleteBulk` |
| `hikari.ReactionAddEvent`, `hikari.ReactionDeleteEvent` | `events.MessageReactionAdd`, `events.MessageReactionRemove` |
| `hikari.MemberCreateEvent`, `hikari.MemberDeleteEvent` | `events.GuildMemberAdd`, `events.GuildMemberRemove` |
| `hikari.BanCreateEvent` | `events.GuildBanAdd` |
| `hikari.GuildAvailableEvent`, `hikari.GuildJoinEvent` | `events.GuildCreate` for both. See [below](#one-event-for-old-and-new-servers) |
| `hikari.GuildLeaveEvent`, `hikari.GuildUnavailableEvent` | `events.GuildDelete` for both, with `event.is_outage` |
| `hikari.GuildChannelCreateEvent` | `events.ChannelCreate` |
| `hikari.GuildThreadCreateEvent`, `hikari.GuildThreadAccessEvent` | `events.ThreadCreate` for both. `event.newly_created` is `True` if the thread is new |
| `hikari.RoleCreateEvent` | `events.GuildRoleCreate` |
| `hikari.VoiceStateUpdateEvent` | `events.VoiceStateUpdate` |
| `hikari.GuildTypingEvent`, `hikari.DMTypingEvent` | `events.TypingStart` |
| `hikari.InteractionCreateEvent` and its kinds | `events.InteractionCreate`. Commands and buttons need no event |
| `hikari.ShardPayloadEvent` | nothing. An event that Phobos does not know arrives as `events.UnknownEvent` |
| `hikari.ExceptionEvent` | nothing. See [below](#an-error-in-a-listener-goes-to-the-log) |
| <code>await bot.wait_for(..., timeout=30, predicate=...)</code> | [`await app.dispatcher.wait_for(..., check, seconds=30)`](guides/events.md#wait-for-the-next-event). After that time, both raise `TimeoutError` |
| <code>with bot.stream(..., timeout=30)</code> | `with app.dispatcher.stream(...)`. It has no timeout and no `filter`. Use `asyncio.timeout` and `if` |
| <code>await bot.dispatch(...)</code> | `app.dispatcher.dispatch(...)` without `await`, with [a class of your own](guides/events.md#events-of-your-own) |

### Intents and permissions

| hikari | Phobos |
| --- | --- |
| `hikari.Intents.ALL_UNPRIVILEGED` | `intents.UNPRIVILEGED`. In both libraries, a bot has it without being told |
| `hikari.Intents.MESSAGE_CONTENT` | [`intents.Intents.MESSAGE_CONTENT`](guides/intents.md#read-the-text-of-messages) |
| `hikari.Intents.GUILD_EMOJIS` | `intents.Intents.GUILD_EXPRESSIONS` |
| `hikari.Intents.DM_MESSAGES`, `hikari.Intents.DM_MESSAGE_REACTIONS` | `intents.Intents.DIRECT_MESSAGES`, `intents.Intents.DIRECT_MESSAGE_REACTIONS` |
| `hikari.Permissions.BAN_MEMBERS` | `permissions.Permissions.BAN_MEMBERS`. Ask it with [`allows(...)`](guides/permissions-and-checks.md#look-at-permissions-in-your-code) |

### Commands

=== "Arc"

    | Arc | Phobos |
    | --- | --- |
    | `@client.include` and `@arc.slash_command("roll", "Roll a die")` | `@app.command()` |
    | `arc.Option[int, arc.IntParams("How many", min=1)]` | [`Annotated[int, commands.integer("How many", min_value=1)]`](guides/commands.md#set-limits) |
    | `arc.StrParams(autocomplete_with=...)` | [`autocomplete=True` and `@roll.suggests`](guides/commands.md#suggest-while-someone-types) |
    | `client.include_slash_group(...)`, `@arc.slash_subcommand(...)` | [`commands.Group`][phobos.commands.Group] |
    | `@arc.user_command("...")`, `@arc.message_command("...")` | `@app.user_command("...")`, `@app.message_command("...")` |
    | `flags=hikari.MessageFlag.EPHEMERAL` | `private=True`, or `ephemeral=True` for the whole command |
    | `autodefer`, `await ctx.defer()` | nothing. After 2 seconds, [Phobos tells Discord](guides/commands.md#answer) that the bot is thinking |
    | `response = await ctx.respond(...)`, `await response.edit(...)` | `await context.update(...)` |
    | `@arc.with_hook(arc.has_permissions(...))` | [`checks=[hooks.Needs(...)]`](guides/permissions-and-checks.md#ask-for-a-permission) |
    | `arc.guild_only` | `checks=[hooks.guild_only]` |
    | `arc.owner_only`, your own hook with `arc.HookResult(abort=True)` | [a check of your own](guides/permissions-and-checks.md#a-check-of-your-own) |
    | `arc.user_limiter(60, 2)` | [`checks=[hooks.Cooldown(2, seconds=60)]`](guides/permissions-and-checks.md#not-too-often) |
    | `@arc.with_concurrency_limit(arc.user_concurrency(1))` | [`hooks=[hooks.Limit(1)]`](guides/permissions-and-checks.md#not-twice-at-the-same-time) |
    | `@arc.with_hook(...)` and `@arc.with_post_hook(...)` | [one hook for both](guides/permissions-and-checks.md#do-something-before-and-after) |
    | `@roll.set_error_handler`, `@client.set_error_handler` | `@roll.handles_errors`, and [`@app.handles_errors`](guides/errors-and-logging.md#handle-an-error-yourself) for the whole bot |
    | `client.set_type_dependency(Bank, bank)`, `arc.inject()` | `app.share(Bank, bank)`, and [a parameter `bank: shared.Shared[Bank]`](guides/shared-values.md) |
    | `arc.GatewayPlugin("games")` and `@arc.loader` | [`plugin = plugins.Plugin("games")`](guides/plugins.md) |
    | `client.load_extensions_from("extensions")` | [`await app.plugins.load_folder("features")`](guides/plugins.md#three-ways-to-load) |
    | `arc.utils.interval_loop(...)`, `arc.utils.cron_loop(...)` | [`@app.every(...)`, `@app.daily(...)`](guides/timers.md) |
    | `default_permissions=`, `is_nsfw=` | [`to_model` in a class](guides/commands.md#who-may-use-it) |
    | `guilds=`, `default_enabled_guilds=` | [an upload by hand](guides/commands.md#when-discord-gets-your-commands) |
    | `client.add_startup_hook(...)` | a function for [`app.run(prepare)`](guides/bot.md#do-something-before-it-connects) |

=== "Crescent"

    | Crescent | Phobos |
    | --- | --- |
    | `@client.include` and `@crescent.command` | `@app.command()`, or a class with `commands.Command` and `app.add(Roll())` |
    | `crescent.option(int, "How many", min_value=1)` in a class | `commands.integer("How many", min_value=1)` in a class |
    | `crescent.option(str, autocomplete=...)` | [`autocomplete=True`, and the method `suggest`](guides/commands.md#suggest-while-someone-types) |
    | `crescent.Group("admin")`, `@admin.child` | [`commands.Group`][phobos.commands.Group] |
    | `@crescent.user_command`, `@crescent.message_command` | `@app.user_command("...")`, `@app.message_command("...")` |
    | `ephemeral=True` | `private=True`, or `ephemeral=True` for the whole command |
    | `await ctx.defer()` | nothing. After 2 seconds, [Phobos tells Discord](guides/commands.md#answer) that the bot is thinking |
    | `await ctx.edit(...)` | `await context.update(...)` |
    | `@crescent.hook(...)` with `crescent.HookResult(exit=True)` | [a check of your own](guides/permissions-and-checks.md#a-check-of-your-own). For permissions, there is `hooks.Needs(...)` |
    | `crescent.ext.cooldowns.cooldown(2, ...)` | [`checks=[hooks.Cooldown(2, seconds=60)]`](guides/permissions-and-checks.md#not-too-often) |
    | `@crescent.hook(..., after=True)` | [one hook for both](guides/permissions-and-checks.md#do-something-before-and-after) |
    | `@crescent.catch_command(...)` | [`@app.handles_errors`](guides/errors-and-logging.md#handle-an-error-yourself), and `isinstance` for the kind of error |
    | `crescent.Client(bot, model)`, `plugin.model` | `app.share(Bank, bank)`, and [a parameter `bank: shared.Shared[Bank]`](guides/shared-values.md) |
    | `plugin = crescent.Plugin()` | [`plugin = plugins.Plugin("games")`](guides/plugins.md) |
    | `client.plugins.load_folder("plugins")` | [`await app.plugins.load_folder("features")`](guides/plugins.md#three-ways-to-load) |
    | `@plugin.load_hook`, `@plugin.unload_hook` | [`@plugin.when_loaded`](guides/plugins.md#open-something-and-close-it-again), with a scope that closes everything again |
    | `@crescent.event` | `@app.listen()`, or `@plugin.listen()` |
    | `crescent.ext.tasks.loop(...)`, `crescent.ext.tasks.cronjob(...)` | [`@app.every(...)`, `@app.daily(...)`](guides/timers.md) |
    | `default_member_permissions=`, `nsfw=`, `crescent.LocaleBuilder` | [`to_model` in a class](guides/commands.md#who-may-use-it) |
    | `guild=`, `default_guild=` | [an upload by hand](guides/commands.md#when-discord-gets-your-commands) |

=== "Lightbulb"

    | Lightbulb | Phobos |
    | --- | --- |
    | `@client.register` and a class with `lightbulb.SlashCommand` | `app.add(Roll())` and a class with `commands.Command`, or a function with `@app.command()` |
    | `@lightbulb.invoke` | nothing. The method is called `run` |
    | `lightbulb.integer("sides", "How many", min_value=1)` | `commands.integer("How many", min_value=1)`. The name is the one of the attribute |
    | `lightbulb.string(..., autocomplete=...)` | [`autocomplete=True`, and the method `suggest`](guides/commands.md#suggest-while-someone-types) |
    | `lightbulb.Group("admin", "...")`, `@admin.register` | [`commands.Group`][phobos.commands.Group] |
    | `lightbulb.UserCommand`, `lightbulb.MessageCommand` | `commands.UserCommand`, `commands.MessageCommand` |
    | `ephemeral=True` | `private=True`, or `ephemeral=True` for the whole command |
    | `await ctx.defer()` | nothing. After 2 seconds, [Phobos tells Discord](guides/commands.md#answer) that the bot is thinking |
    | `await ctx.edit_response(...)` | `await context.update(...)` |
    | `lightbulb.prefab.has_permissions(...)` | [`checks=[hooks.Needs(...)]`](guides/permissions-and-checks.md#ask-for-a-permission) |
    | `lightbulb.prefab.owner_only`, `lightbulb.prefab.has_roles(...)` | [a check of your own](guides/permissions-and-checks.md#a-check-of-your-own) |
    | `lightbulb.prefab.sliding_window(60, 2, "user")` | [`checks=[hooks.Cooldown(2, seconds=60)]`](guides/permissions-and-checks.md#not-too-often) |
    | `lightbulb.prefab.max_concurrency(1, "user")` | [`hooks=[hooks.Limit(1)]`](guides/permissions-and-checks.md#not-twice-at-the-same-time) |
    | `@lightbulb.hook(lightbulb.ExecutionSteps.CHECKS)` | [a check of your own](guides/permissions-and-checks.md#a-check-of-your-own) |
    | `@lightbulb.hook(...)` with another step | [a hook with a `yield`](guides/permissions-and-checks.md#do-something-before-and-after) |
    | `@client.error_handler` | [`@app.handles_errors`](guides/errors-and-logging.md#handle-an-error-yourself) |
    | `client.di.registry_for(...).register_value(Bank, bank)` | `app.share(Bank, bank)`, and [a parameter `bank: shared.Shared[Bank]`](guides/shared-values.md) |
    | `loader = lightbulb.Loader()` | [`plugin = plugins.Plugin("games")`](guides/plugins.md) |
    | `client.load_extensions(...)`, `client.load_extensions_from_package(...)` | [`await app.plugins.load_folder("features")`](guides/plugins.md#three-ways-to-load) |
    | `client.reload_extensions(...)` | [`await app.plugins.reload(...)`](guides/plugins.md#change-the-code-while-the-bot-runs) |
    | `@client.task(lightbulb.uniformtrigger(hours=1))`, `lightbulb.crontrigger(...)` | [`@app.every(...)`, `@app.daily(...)`](guides/timers.md) |
    | `default_member_permissions=`, `nsfw=`, `localize=` | [`to_model` in a class](guides/commands.md#who-may-use-it) |
    | `guilds=`, `default_enabled_guilds=` | [an upload by hand](guides/commands.md#when-discord-gets-your-commands) |

=== "Tanjun"

    | Tanjun | Phobos |
    | --- | --- |
    | `@component.with_command` and `@tanjun.as_slash_command("roll", "Roll a die")` | `@app.command()` |
    | `@tanjun.as_message_command("roll")`, `client.add_prefix("!")` | the same function, and [`prefix="!"`](guides/chat-commands.md) for the bot |
    | `@tanjun.with_int_slash_option("sides", "How many", min_value=1)` | [`Annotated[int, commands.integer("How many", min_value=1)]`](guides/commands.md#set-limits) |
    | `@tanjun.with_str_slash_option(..., autocomplete=...)` | [`autocomplete=True` and `@roll.suggests`](guides/commands.md#suggest-while-someone-types) |
    | `tanjun.slash_command_group("admin", "...")`, `@admin.as_sub_command(...)` | [`commands.Group`][phobos.commands.Group] |
    | `@tanjun.as_user_menu("...")`, `@tanjun.as_message_menu("...")` | `@app.user_command("...")`, `@app.message_command("...")` |
    | `default_to_ephemeral=True`, `ctx.create_initial_response(..., ephemeral=True)` | `ephemeral=True` for the whole command, `private=True` for one answer |
    | `await ctx.defer()` | nothing. After 2 seconds, [Phobos tells Discord](guides/commands.md#answer) that the bot is thinking |
    | `await ctx.edit_initial_response(...)` | `await context.update(...)` |
    | `@tanjun.with_author_permission_check(...)` | [`checks=[hooks.Needs(...)]`](guides/permissions-and-checks.md#ask-for-a-permission) |
    | `@tanjun.with_guild_check` | `checks=[hooks.guild_only]` |
    | `@tanjun.with_owner_check`, `@tanjun.with_check(...)` | [a check of your own](guides/permissions-and-checks.md#a-check-of-your-own) |
    | `tanjun.InMemoryCooldownManager`, `@tanjun.with_cooldown("...")` | [`checks=[hooks.Cooldown(2, seconds=60)]`](guides/permissions-and-checks.md#not-too-often) |
    | `@tanjun.with_concurrency_limit("...")` | [`hooks=[hooks.Limit(1)]`](guides/permissions-and-checks.md#not-twice-at-the-same-time) |
    | `tanjun.Hooks` with `with_pre_execution`, `with_post_execution` | [one hook for both](guides/permissions-and-checks.md#do-something-before-and-after) |
    | `with_on_error` of the hooks | `@roll.handles_errors`, and [`@app.handles_errors`](guides/errors-and-logging.md#handle-an-error-yourself) for the whole bot |
    | `raise tanjun.CommandError("...")` | `raise errors.CheckFailedError("...")`, also in the middle of a command |
    | `client.set_type_dependency(Bank, bank)`, `alluka.Injected[Bank]` | `app.share(Bank, bank)`, and [a parameter `bank: shared.Shared[Bank]`](guides/shared-values.md) |
    | `tanjun.Component` and `component.make_loader()` | [`plugin = plugins.Plugin("games")`](guides/plugins.md) |
    | `client.load_modules("...")`, `client.load_directory("...")` | [`await app.plugins.load_folder("features")`](guides/plugins.md#three-ways-to-load) |
    | `tanjun.HotReloader` | [`await app.plugins.reload(...)`](guides/plugins.md#change-the-code-while-the-bot-runs). Nothing watches the files |
    | `@tanjun.as_interval(...)`, `@tanjun.as_time_schedule(...)` | [`@app.every(...)`, `@app.daily(...)`](guides/timers.md) |
    | `default_member_permissions=`, `dm_enabled=`, `nsfw=` | [`to_model` in a class](guides/commands.md#who-may-use-it) |
    | `tanjun.to_color`, `tanjun.to_datetime` and other converters | take a `str`, read it in the command, and raise [`errors.BadValueError`][phobos.errors.BadValueError] if it does not fit |

The checks and hooks of Phobos are a list. `checks=[one, two]` stands in `@app.command(...)`, in a class, in a group, in a plugin, or [in the bot itself](guides/permissions-and-checks.md#for-many-commands-at-once).

What the libraries call `ctx` is the `context` in Phobos:

| hikari | Phobos |
| --- | --- |
| `ctx.user`, `ctx.author` | `context.user` |
| `ctx.member` | `context.member`, which is `None` in a direct message |
| `ctx.member.permissions` | `await context.fetch_permissions()` |
| `ctx.get_guild()` | `context.guild_id`, or `await context.fetch_guild()` |
| `ctx.respond_with_modal(...)`, `ctx.create_modal_response(...)` | [`await context.open_form(...)`](guides/components.md#a-form) |

In the types of the options, a person, a channel or a role is mostly an ID:

| hikari | Phobos | What you get |
| --- | --- | --- |
| `hikari.Member` | `models.Member` | the member, with the IDs of their roles |
| `hikari.User` | `commands.UserId` | an ID |
| `hikari.PartialChannel` and its kinds | `commands.ChannelId` | an ID |
| `hikari.Role` | `commands.RoleId` | an ID |
| `hikari.Attachment` | `models.Attachment` | the address and the size, [but not what is inside](guides/commands.md#take-a-file) |

### Messages and embeds

| hikari | Phobos |
| --- | --- |
| <code>message.respond("Hi")</code> | `await event.respond("Hi")` |
| <code>message.respond("Hi", reply=True)</code> | `await event.reply("Hi")` |
| <code>message.add_reaction(...)</code> | `await event.react(...)` |
| <code>respond("Hi", embed=embed)</code> | `respond(layouts.Message(content="Hi", embeds=[embed]))` |
| `hikari.Embed(title="Score")` | [`layouts.Embed(title="Score")`](guides/layouts.md#an-embed) |
| `embed.add_field("Coins", "7", inline=True)` | `fields=[layouts.Field(name="Coins", value="7", inline=True)]` |
| `embed.set_footer("Bye")` | `footer=layouts.Footer(text="Bye")` |
| `embed.set_image("https://...")` | `image="https://..."` |
| `hikari.Color(0xDD88CC)` | the number, here `0xDD88CC` |
| `hikari.File("cat.png")`, `hikari.Bytes(data, "cat.png")` | [`layouts.File(name="cat.png", data=data)`](guides/layouts.md#files-and-pictures), always with the bytes |
| `hikari.impl.PollBuilder` | [`layouts.Poll`](guides/layouts.md#a-poll) |
| <code>user_mentions=</code>, <code>role_mentions=</code>, <code>mentions_everyone=</code> | [`mentions=layouts.Mentions(...)`](#people-in-a-text-get-a-ping) |

### Buttons, menus and forms

| hikari and Miru | Phobos |
| --- | --- |
| `miru.View` with `@miru.button(label="Pay")` | [`@app.button("pay", "Pay", ...)`](guides/components.md#a-button) for each button |
| `client.start_view(view)` | nothing. The bot knows the button from the start |
| `miru.View(timeout=None)` with your own `custom_id` | nothing. Every button works after a restart |
| `@miru.text_select(...)`, `@miru.user_select(...)` | [`components.Menu`](guides/components.md#a-menu) with a [`components.MenuKind`][phobos.components.MenuKind] |
| `miru.Modal` with `miru.TextInput` | [`@app.form(...)`](guides/components.md#a-form) with `components.TextField` |
| `ctx.edit_response(...)` | `await context.update(...)` |
| `view_check` | `checks=` of the button, the same ones as for commands |
| `on_timeout`, `view.stop()` | nothing. [Put an end into the state](guides/components.md#a-button-that-remembers) of the button |
| `await view.wait()` | nothing. What comes after the click goes into the function of the button |
| `miru.ext.nav.NavigatorView` | [`components.Pages`](guides/components.md#pages-to-turn) |
| <code>bot.rest.build_message_action_row()</code> | `layouts.row(...)` |
| `row.add_interactive_button(style, "vote:7", label="Vote")` | `vote.build(Vote(song_id=7))`. See [below](#a-button-keeps-its-data-in-itself) |
| `row.add_link_button(url, label="Read")` | [`models.Button`](guides/components.md#a-button) with a `url` |
| `hikari.impl.InteractionModalBuilder` | [`components.Form`](guides/components.md#a-form) |
| `hikari.impl.ContainerComponentBuilder` | [`layouts.box(...)`](guides/layouts.md#a-layout) |
| `hikari.impl.TextDisplayComponentBuilder` | `layouts.text(...)` |
| `hikari.impl.SectionComponentBuilder`, `hikari.impl.SeparatorComponentBuilder` | `layouts.section(...)`, `layouts.separator(...)` |
| `hikari.impl.ThumbnailComponentBuilder`, `hikari.impl.MediaGalleryComponentBuilder` | `layouts.picture(...)`, or [`models.MediaGallery`](guides/layouts.md#parts-without-a-function) for several pictures |

`lightbulb.components.Menu` and `lightbulb.components.Modal` are like `miru.View` and `miru.Modal`.

### REST calls

The calls of Phobos have [the names from Discord's documentation](guides/rest.md#find-the-right-call). So <code>fetch_</code> becomes `get_`, <code>edit_</code> becomes `modify_`, and there is often a `guild_` in it. These you need most:

| <code>bot.rest</code> in hikari | `app.rest` in Phobos |
| --- | --- |
| <code>fetch_guild</code>, <code>fetch_channel</code>, <code>fetch_user</code> | `get_guild`, `get_channel`, `get_user` |
| <code>fetch_member</code>, <code>fetch_message</code> | `get_guild_member`, `get_channel_message` |
| <code>fetch_my_user</code>, <code>fetch_application</code> | `get_current_user`, `get_current_application` |
| <code>fetch_messages(...).limit(50)</code> | `history(channel_id, most=50)` |
| <code>fetch_members</code>, <code>fetch_bans</code> | `guild_members`, `guild_bans` |
| <code>create_message</code> | `send_message` for text, and `send` for a whole message |
| <code>edit_message</code>, <code>delete_message</code> | the same names |
| <code>delete_messages</code> | `bulk_delete_messages` |
| <code>add_reaction</code> | `react` |
| <code>trigger_typing</code> | `show_typing`, for ten seconds |
| <code>create_dm_channel</code> | `open_direct_message` |
| <code>create_message_thread</code> | `start_thread` |
| <code>create_guild_text_channel</code>, <code>create_guild_voice_channel</code> and others | `create_guild_channel`, with a `type=` |
| <code>create_role</code>, <code>edit_role</code> | `create_guild_role`, `modify_guild_role` |
| <code>edit_member</code>, <code>add_role_to_member</code> | `modify_guild_member`, `add_guild_member_role` |
| <code>ban_user</code>, <code>unban_user</code>, <code>kick_user</code> | `create_guild_ban`, `remove_guild_ban`, `remove_guild_member` |
| <code>execute_webhook</code> | [`restful.WebhookClient(...)`](guides/webhooks.md) and `send` |
| <code>reason=</code> | the same |
| `hikari.UNDEFINED`, `hikari.UndefinedOr[str]` | [`msgspec.UNSET`, `restful.Maybe[str]`](guides/rest.md#leave-out-or-none) |
| `hikari.Snowflake` | `models.Snowflake`. Both know `created_at` |
| `hikari.Snowflakeish`, `hikari.SnowflakeishOr` | `int`. See [below](#a-rest-call-takes-ids) |
| `hikari.ForbiddenError`, `hikari.NotFoundError` | `errors.ForbiddenError`, `errors.NotFoundError` |
| `hikari.HTTPResponseError` | `errors.HTTPError` |

`history`, `guild_members` and `guild_bans` ask for more while you go through them. Use `async for`, as in hikari.

### Servers and members

The objects can act, as in hikari. Some can do more: a role has `role.edit(...)`, and a server has `guild.create_role(...)`.

| hikari | Phobos |
| --- | --- |
| <code>event.get_guild()</code>, <code>event.get_channel()</code> | [the cache](guides/cache.md) with `event.guild_id` and `event.channel_id` |
| <code>bot.cache.get_guild(...)</code>, <code>bot.cache.get_role(...)</code> | `memory.guilds.get(...)`, `memory.roles.get(...)`, if your cache is called `memory` |
| <code>bot.cache.get_member(guild, user)</code> | `memory.members.get(guild_id, {}).get(user_id)` |
| <code>event.old_message</code>, <code>event.old_role</code> | [the cache and the right order](guides/cache.md#messages-and-what-was-there-before) |
| <code>member.id</code> | `member.user_id` |
| <code>member.username</code> | `member.user.username`. The `user` can be `None`, so `member.display_name` is often easier |
| <code>member.role_ids</code> | `member.roles`. These are IDs too, but without the one of `@everyone` |
| <code>member.nickname</code> | `member.nick` |
| <code>member.edit(communication_disabled_until=...)</code> | `member.timeout(...)` |
| <code>guild.create_text_channel("news")</code> | `guild.create_channel(name="news")` |
| <code>user.send("Hi")</code>, <code>member.send("Hi")</code> | the same |
| <code>user.make_avatar_url(size=256)</code> | `models.with_size(user.avatar_url, 256)` |

## The differences that bite

The first ones are the worst, because nothing tells you about them. Everything looks fine, and the bot does the wrong thing.

### A check raises an error

In Tanjun and in the <code>view_check</code> of Miru, a check says no with `return False`. In Arc and Crescent, it returns a <code>HookResult</code>. Phobos does not look at what a check returns, so this one lets **everybody** in:

```python
OWNER_ID = 1100000000000000000  # Your own user ID.


async def wrong(context: interactions.Context) -> bool:
    return context.user.id == OWNER_ID


async def right(context: interactions.Context) -> None:
    if context.user.id != OWNER_ID:
        raise errors.CheckFailedError("Only my owner may do that.")
```

Go through all your checks, one by one, and test that they say no.

A hook in Lightbulb raises an error too, but it can be any error. In Phobos, take [`errors.CheckFailedError`][phobos.errors.CheckFailedError]. The person reads its text, so you do not need a handler for it. Most other errors count as a failure, and then they read only "Something went wrong."

### A member is not equal to a user

hikari compares only the IDs of people, so <code>member == ctx.user</code> works. In Phobos, a member and a user are two different things. `who == context.user` is always false, and a rule such as "not yourself" does nothing. Compare the IDs:

```python
@app.command()
async def gift(context: interactions.Context, who: models.Member) -> None:
    """Give somebody a coin."""
    if who.user_id == context.user.id:
        raise errors.CheckFailedError("Give it to somebody else.")
    await context.respond(f"One coin for {who.mention}.")
```

Do not wait for your type checker here. Mypy says nothing about this and about `return False` in a check, and pyright finds only the first one, in its strict mode.

### People in a text get a ping

A message of hikari pings nobody, until you write <code>user_mentions=True</code>. A message of Phobos pings the people in its text. Roles and `@everyone` stay silent in both.

So look at every place where your bot shows a name with `mention`: a list of winners, a log, the text that somebody has written. If nobody should get a ping, say so:

```python
quiet = layouts.Message(
    content=f"{user.mention} has 7 coins.",
    mentions=layouts.Mentions(users=False),
)
await channel.send(quiet)
```

[Whom a message pings](guides/layouts.md#whom-a-message-pings) has the rest.

### An edit replaces the whole message

In hikari, <code>message.edit("Done")</code> changes the text, and the embeds stay, because they are `UNDEFINED`. In Phobos, the message looks exactly like the new one after `edit` and `update`. What you leave out is gone: the text, embeds, buttons and files. [Change a message](guides/layouts.md#change-a-message) has a good way to deal with it.

This is only so for messages. For everything else, such as `member.edit(...)` and `app.rest.modify_guild_role(...)`, what you leave out stays as it was, as in hikari.

### The first start replaces your commands

Phobos uploads all commands of the bot in one list, and this list takes the place of the old one. The libraries for hikari do that too. So when you start your new bot with the token of the old one, all commands that you have not written again yet are gone. [Try the new bot with a second app](#1-make-a-second-app).

There is one exception. Commands that you gave to a single server, for example with <code>guilds=</code>, stay there. People then see a command twice, or one that the new bot does not know. This function takes them away. Call it once in [`prepare`](guides/bot.md#do-something-before-it-connects):

```python
SERVER_ID = 1100000000000000000  # The server that has the old commands.


async def remove_old_commands() -> None:
    application = await app.rest.get_current_application()
    await app.rest.bulk_overwrite_guild_application_commands(
        application.id, SERVER_ID, commands=[]
    )
```

### One event for old and new servers

hikari has `GuildAvailableEvent` for the servers that the bot is in already, and `GuildJoinEvent` for a new one. Phobos has only `events.GuildCreate`. It comes for **every** server at each start. If you send a greeting there, all servers get it again after every restart. Look at the time first:

```python
@app.listen()
async def say_hello(event: events.GuildCreate) -> None:
    now = datetime.datetime.now(datetime.UTC)
    joined = event.joined_at
    if joined is None or now - joined > datetime.timedelta(minutes=1):
        return
    if event.system_channel_id is not None:
        await app.rest.send_message(event.system_channel_id, "Hello!")
```

In the same way, `events.GuildDelete` also comes when Discord has a problem. Look at `event.is_outage` before you delete the data of a server.

### Nothing is remembered

hikari remembers servers, channels, roles, members, voice states and 300 messages from the start. A bot of Phobos remembers nothing, until you [add a cache](guides/cache.md):

```python
memory = cache.Cache(messages=300)
app.add_listener(memory)
```

This is the other way round than `hikari.impl.CacheSettings`, where you turn things off. And there is less in it: no voice states, no presences and no invites. [What it does not know](guides/cache.md#what-it-does-not-know) shows how to remember more. For `cache.Cache(members=True)`, you also have to [ask for the members](guides/cache.md#the-people-of-a-server) yourself.

Many bots need no cache, because an ID is enough. `await app.rest.send_message(event.channel_id, "Hi")` needs no channel.

### A timer waits before its first run

`@app.every(datetime.timedelta(hours=1))` runs for the first time [after one hour](guides/timers.md#when-the-first-run-comes). In Lightbulb and Tanjun, it is the same. But <code>arc.utils.interval_loop</code> and <code>crescent.ext.tasks.loop</code> run at once.

An error is different too. A loop of Arc stops after its fourth error, and a task of Lightbulb after its first one, if you do not set <code>max_failures</code>. A timer of Phobos writes the error into the log, and comes back the next time.

### A field of a form must have an answer

`miru.TextInput` has <code>required=False</code> if you do not say anything. `components.TextField` has `required=True`. So people cannot send the form as long as something is empty. Write `components.TextField("Anything else?", required=False)` where they may leave it out.

### An error in a listener goes to the log

There is no `ExceptionEvent`. If a function with `@app.listen()` fails, the log has the error and the place in your code, and all others go on. `@app.handles_errors` gets [only errors with a person](guides/errors-and-logging.md#without-a-person) who waits for an answer: from commands, buttons and forms.

### A missing intent stops the bot

hikari warns you if you listen to an event without its intent, and the bot starts. Phobos does not start:

```text
The bot did not start.
- welcome would never hear GuildMemberAdd. Write intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS, and turn it on in Discord's developer portal.
```

Other mistakes also show themselves [before the bot connects](guides/errors-and-logging.md#mistakes-before-the-start), such as an option without a type.

### A REST call takes IDs

hikari takes an ID or an object in most places. The calls of `app.rest` want the number:

```python
await app.rest.send_message(channel.id, "Hi")
```

If you give it the channel itself, you get an error:

```text
TypeError: unsupported format string passed to Channel.__format__
```

Mypy and pyright find this mistake before you start the bot. If you have the object, its methods are often shorter: `await channel.send("Hi")`.

### An answer returns nothing

`context.respond` does not return a message or an ID. To change the first answer, call `context.update`. If you need the message itself, [send it with `app.rest`](guides/commands.md#answer).

### An object does not change

A model in Phobos stays as it was when it came from Discord, and so do the things that you build. There is no <code>add_field</code> and no <code>set_image</code>. Collect the fields first, and then make the embed in one call:

```python
coins = {"Ada": 7, "Grace": 9}
fields = [
    layouts.Field(name=name, value=str(number), inline=True)
    for name, number in coins.items()
]
embed = layouts.Embed(title="Coins", color=0xDD88CC, fields=fields)
await channel.send(layouts.Message(embeds=[embed]))
```

### A button keeps its data in itself

A `miru.View` lives in the memory of the bot. After 120 seconds without a click, or after a restart, its buttons are dead, unless you do more for them. In Phobos, there is no such object. What a button has to know is its [state](guides/components.md#a-button-that-remembers), and Discord keeps it in the `custom_id` of the button:

```python
class Vote(models.Model, frozen=True, kw_only=True):
    song_id: int


@app.button("vote", "I like it", Vote)
async def vote(context: interactions.Context, state: Vote) -> None:
    await context.respond(f"One more for {state.song_id}.", private=True)


row = layouts.row(vote.build(Vote(song_id=7)))
await channel.send(layouts.Message(content="Song 7", components=[row]))
```

Maybe you have done this by hand in hikari, with a `custom_id` such as `vote:7`. Then this is the same idea, and Phobos writes and reads the text for you.

There is little space, because a `custom_id` has at most 100 characters. If you have put a list or an open game into <code>self</code>, store it in a database, and put only its number into the state.

Everybody can click a button for as long as the message exists. So a button that belongs to one person [needs their ID](guides/components.md#a-button-that-remembers).

### A function asks for a value by its type

With alluka and linkd, almost every function can ask for a value, and one value can be made from others. In Phobos, you share an object, and a parameter with the type `shared.Shared` asks for it:

```python
class Database:
    async def count_coins(self, user_id: int) -> int:
        return 5


app.share(Database, Database())


@app.command()
async def balance(
    context: interactions.Context, database: shared.Shared[Database]
) -> None:
    """See how many coins you have."""
    number = await database.count_coins(context.user.id)
    await context.respond(f"You have {number}.")
```

- It works for commands, buttons, forms and events, but [not for checks, hooks and timers](guides/shared-values.md#who-can-ask). Make those with a function that has the value already.
- The parameter has no default value. Leave out `arc.inject()` and <code>INJECTED</code>. If nobody has shared the value, the bot does not start, and it says which command is waiting for it.
- For a value that is new for each call, there is [`put_opener`](guides/shared-values.md#something-new-for-each-call).

## What Phobos does not have

hikari and its libraries can do all this, and Phobos cannot, or you have to write it yourself:

- **The gateway**
    - No bot that chooses the number of its shards by itself. [A few lines](guides/sharding.md#let-discord-choose-the-number) do it.
    - No <code>heartbeat_latency</code>, and no settings for a proxy, as `hikari.impl.ProxySettings` has them.
- **REST**
    - No web server of its own, as `hikari.RESTBot` has one. [You bring the server](guides/http-endpoint.md).
    - No bot calls with the token of a person. In the place of `hikari.RESTApp` with a <code>Bearer</code> token, Phobos has [a client of its own](guides/people.md), with only the calls that such a token may make.
    - No <code>forward_message</code> and no <code>create_voice_message</code>.
    - No `RateLimitTooLongError` for a bot. Its calls wait for as long as Discord says. Only [calls for a person](guides/people.md#limits) give up after ten seconds.
- **The cache**
    - No voice states, presences, invites, users or direct channels. For one voice state, ask Discord with `app.rest.get_user_voice_state(...)`.
- **Commands**
    - No ready check for a role, for the owner of the bot, or for the permissions of the bot. [The first two](guides/permissions-and-checks.md#a-check-of-your-own) are examples in the guide.
    - No option for "a person or a role", and no shortest length for a text. An option for a channel shows all kinds of channels.
    - No commands for only some servers, except [by hand](guides/commands.md#when-discord-gets-your-commands).
    - No setting for the permissions, for other languages, or for direct messages. You can write them into [`to_model`](guides/commands.md#who-may-use-it).
    - No converters for options, as in Lightbulb and Tanjun.
- **Buttons and forms**
    - No class that holds several buttons together, as `miru.View` does.
    - A text field cannot have a text in it at the beginning.
- **Timers and plugins**
    - No times such as `0 9 * * 1`. There are `every`, `daily` and [a rule of your own](guides/timers.md#a-rule-of-your-own).
    - Nothing that loads a plugin again when its file changes, as `tanjun.HotReloader` does.
- **Voice**
    - Nothing that plays from the internet, as Lavalink can. `audio.open_file` opens files on your computer.
    - No setting for the loudness, and no jump to another place in the song. [The guide](guides/voice.md#songs-one-after-the-other) has a player with a queue that can skip and pause.
- **Around it**
    - No Python older than 3.12. hikari works from 3.11.

Then there is something that no table shows. Many bots run with hikari, and people have found and repaired its mistakes for years. Phobos is new.

In the other direction, Phobos has things that hikari and these libraries do not. It can [play and hear sound](guides/voice.md) without a second server, and it can [test a command](guides/testing.md) without Discord. And if the bot has a prefix, every slash command also works [in chat](guides/chat-commands.md). In Tanjun, a function needs a second decorator for that.

## Move your bot, step by step

Do not change your old bot. Write the new one beside it, one extension after the other, and switch when it can do everything that you need.

### 1. Make a second app

In the [Developer Portal](https://discord.com/developers/applications), make a new app with a token of its own, and invite it into a server where you can try things. [Your first bot](tutorial/first-bot.md#3-create-the-app) shows each click. If your bot needs a privileged intent, turn it on for the new app too.

Do not try the new bot with the old token. The first start [replaces your commands](#the-first-start-replaces-your-commands), and if both programs run, both answer to everything.

### 2. Make a new project

Phobos needs Python 3.12 or newer. Make a new folder with `uv init`, and add Phobos there:

--8<-- "install.md"

### 3. Start with an empty bot

```python title="bot.py"
import os

from phobos import bot
from phobos import intents

app = bot.Bot(
    os.environ["DISCORD_TOKEN"],
    intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT,
)


async def prepare() -> None:
    await app.plugins.load_folder("features")


app.run(prepare)
```

Take over your intents, and leave out `MESSAGE_CONTENT` if you do not read messages. What was in a listener for `hikari.StartingEvent` or in a startup hook goes into `prepare`: open the database, [share it](#a-function-asks-for-a-value-by-its-type), load the plugins. `features` is a folder beside `bot.py`, with one file for each plugin. An empty folder is an error, so start the bot after the next step.

Code that knows nothing about Discord, such as your database, can stay as it is.

### 4. Move one extension after the other

Start with a small one. This one counts messages:

=== "Arc"

    <!-- unchecked: This is hikari with Arc. -->

    ```python title="extensions/activity.py"
    import collections

    import arc
    import hikari

    plugin = arc.GatewayPlugin("activity")
    messages = collections.Counter[int]()


    @plugin.listen()
    async def count(event: hikari.MessageCreateEvent) -> None:
        messages[event.author_id] += 1


    @plugin.include
    @arc.slash_command("activity", "See how much you write")
    async def activity(ctx: arc.GatewayContext) -> None:
        await ctx.respond(f"{messages[ctx.user.id]} messages.")


    @arc.loader
    def load(client: arc.GatewayClient) -> None:
        client.add_plugin(plugin)
    ```

=== "Crescent"

    <!-- unchecked: This is hikari with Crescent. -->

    ```python title="extensions/activity.py"
    import collections

    import crescent
    import hikari

    plugin = crescent.Plugin[hikari.GatewayBot, None]()
    messages = collections.Counter[int]()


    @plugin.include
    @crescent.event
    async def count(event: hikari.MessageCreateEvent) -> None:
        messages[event.author_id] += 1


    @plugin.include
    @crescent.command(name="activity", description="See how much you write")
    async def activity(ctx: crescent.Context) -> None:
        await ctx.respond(f"{messages[ctx.user.id]} messages.")
    ```

=== "Lightbulb"

    <!-- unchecked: This is hikari with Lightbulb. -->

    ```python title="extensions/activity.py"
    import collections

    import hikari
    import lightbulb

    loader = lightbulb.Loader()
    messages = collections.Counter[int]()


    @loader.listener(hikari.MessageCreateEvent)
    async def count(event: hikari.MessageCreateEvent) -> None:
        messages[event.author_id] += 1


    @loader.command
    class Activity(
        lightbulb.SlashCommand,
        name="activity",
        description="See how much you write",
    ):
        @lightbulb.invoke
        async def invoke(self, ctx: lightbulb.Context) -> None:
            await ctx.respond(f"{messages[ctx.user.id]} messages.")
    ```

=== "Tanjun"

    <!-- unchecked: This is hikari with Tanjun. -->

    ```python title="extensions/activity.py"
    import collections

    import hikari
    import tanjun

    component = tanjun.Component()
    messages = collections.Counter[int]()


    @component.with_listener()
    async def count(event: hikari.MessageCreateEvent) -> None:
        messages[event.author_id] += 1


    @component.with_command
    @tanjun.as_slash_command("activity", "See how much you write")
    async def activity(ctx: tanjun.abc.SlashContext) -> None:
        await ctx.respond(f"{messages[ctx.author.id]} messages.")


    loader = component.make_loader()
    ```

In Phobos, it is a plugin:

```python title="features/activity.py"
import collections

from phobos import events
from phobos import interactions
from phobos import plugins

plugin = plugins.Plugin("activity")
messages = collections.Counter[int]()


@plugin.listen()
async def count(event: events.MessageCreate) -> None:
    messages[event.author.id] += 1


@plugin.command()
async def activity(context: interactions.Context) -> None:
    """See how much you write."""
    await context.respond(f"{messages[context.user.id]} messages.")
```

`load_folder` finds the variable `plugin`. You need no function that adds it or takes it away: Phobos removes commands, listeners and timers when the plugin goes. [Plugins](guides/plugins.md) can also be classes, and they can open something and close it again.

For each extension, look at these things:

1. Every command: `ctx` becomes `context`, and the types of the options change as in [the table](#commands). It also needs a description. Arc and Crescent take a command without one, and Phobos does not.
2. Every check: it [raises an error](#a-check-raises-an-error).
3. Every `==` with a person: compare [the IDs](#a-member-is-not-equal-to-a-user).
4. Every text with a `mention`: [who gets a ping](#people-in-a-text-get-a-ping)?
5. Every `edit`: name everything that should stay.
6. Every event: change the name, and look for <code>get_guild()</code>, <code>get_channel()</code> and <code>old_message</code>.
7. Every call of <code>bot.rest</code>: change the name, and give it IDs.

### 5. Write tests

This is new, and it saves much time. A test runs a command without Discord and without a token. Begin with the commands that not everybody may use. This one has the check from [above](#a-check-raises-an-error):

```python
@commands.command(checks=[right])
async def secrets(context: interactions.Context) -> None:
    """Show what only the owner may see."""
    await context.respond("Here they are.", private=True)


async def test_a_stranger_gets_nothing() -> None:
    answers = await testing.run(secrets)

    assert answers[0].content == "Only my owner may do that."
```

[Testing](guides/testing.md) shows how to start it, and what else you can test: options, buttons, events and plugins. Let mypy or pyright read the program too. They find most names that have changed.

### 6. Switch

1. Stop the old bot, and make sure that it does not start again by itself.
2. Did you give commands to a single server? Then [take them away](#the-first-start-replaces-your-commands) at the first start.
3. Start the new bot with the old token.
4. Send the messages with buttons again, and delete the old ones. Phobos does not know the buttons of hikari and Miru. If somebody clicks one, the bot does nothing, and the log says `Someone used a button or a form that is not from Phobos.`

If something goes wrong, stop the new bot and start the old one. It uploads its commands again.

??? question "I cannot send my old messages again. Can the new bot answer their buttons?"

    Yes, if the `custom_id` says everything, such as `vote:7`. Listen to the click yourself:

    ```python
    @app.listen()
    async def answer_old_buttons(event: events.InteractionCreate) -> None:
        name, _, number = event.data.custom_id.partition(":")
        if name != "vote":
            return
        context = interactions.InteractionContext(event, app.rest)
        await context.respond(f"One more for {number}.", private=True)
    ```

    This is not a button for Phobos, so nobody helps you here. There are no checks, no answer after an error, and no "thinking". Answer within 3 seconds.

--8<-- "help.md"

## Next

- [Your first bot](tutorial/first-bot.md): the tutorial starts from zero, and it is short if you know Discord
- [Plugins](guides/plugins.md): what an extension becomes
- [Buttons, menus and forms](guides/components.md): the part that differs most
- [Security](guides/security.md): what a bot must not do by accident
