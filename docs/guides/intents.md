# Intents

An intent is a switch for one group of [events](events.md), such as everything about messages. When your bot connects, it tells Discord which switches are on. Discord never sends the events of the others.

## What you get without doing anything

A bot that says nothing about intents gets [`intents.UNPRIVILEGED`][phobos.intents.UNPRIVILEGED]. These are all intents that need nobody's permission. Three are missing, because they show a lot about people. Discord calls them privileged intents:

| Intent | What it brings | Discord's pages call it |
| --- | --- | --- |
| `MESSAGE_CONTENT` | what people write in servers | Message Content |
| `GUILD_MEMBERS` | who joins, leaves or changes, and the list of all members | Guild Members |
| `GUILD_PRESENCES` | who is online, and what they are playing | Guild Presences |

`intents.PRIVILEGED` is the name for all three together. Commands, buttons and forms need no intent at all.

## Turn on a privileged intent

You have to do it in two places. First, Discord has to allow it:

1. Open the [Developer Portal](https://discord.com/developers/applications), and choose your app.
2. Open the page **Bot**.
3. Under **Privileged Gateway Intents**, turn on what you need, and save. The portal says server and not guild, so the switch for `GUILD_MEMBERS` is **Server Members Intent**.

Then your bot has to ask for it. Write a `|` between the intents, which means "and also":

```python title="bot.py"
import os

from phobos import bot
from phobos import events
from phobos import intents

app = bot.Bot(
    os.environ["DISCORD_TOKEN"],
    intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS,
)


@app.listen()
async def welcome(event: events.GuildMemberAdd) -> None:
    print(event.display_name, "has joined.")


app.run()
```

If you do only the first step, the events still do not come. If you do only the second, Discord refuses the connection, and the bot ends with [the error below](#what-goes-wrong). A bot that runs already keeps its old intents, so start it again after a change.

## Read the text of messages

`MESSAGE_CONTENT` is different from the others, because it brings no events of its own. A `MessageCreate` comes without it too, but parts of the message are empty: `content`, `embeds`, `attachments`, `components` and `poll`.

There are messages that your bot can always read:

- messages that it has sent itself
- direct messages to the bot
- messages that mention the bot
- replies to a message of the bot, if the person has left the ping on. This does not count for a reply to the answer of a slash command.
- the message on which someone uses a [message command](commands.md#a-right-click)

So before you turn it on, think about another way. A slash command gets its options without any intent. The command after a right click on a message gets the whole message. A form asks people for a text. If you only want to know that someone wrote, and not what, you do not need it either.

For commands such as `!ping`, you do need it. [Chat commands](chat-commands.md) shows them.

## Know the members

Without `GUILD_MEMBERS`, your bot hears nothing when people join or leave. It also cannot get the list of all members with `guild.fetch_members()`. But these things work:

```python
@app.command()
async def about(context: interactions.Context, who: models.Member) -> None:
    """Show since when somebody is here."""
    await context.respond(f"{who.display_name} joined on {who.joined_at}.")


@app.command()
async def find(context: interactions.Context, name: str) -> None:
    """Look for a member."""
    guild = await context.fetch_guild()
    found = await guild.search_members(name)
    names = [member.display_name for member in found]
    await context.respond(", ".join(names) or "I found nobody.")
```

Commands and buttons always bring the member who used them, with all roles. `guild.fetch_member(user_id)` gets one member if you know the ID.

## See who is online

`GUILD_PRESENCES` brings a `PresenceUpdate` each time someone comes online, goes away or starts a game. In a big server, that happens all the time, so take this intent only if your bot is really about it. If you only want to know how many people are online, ask for the server `with_counts`, and look at `approximate_presence_count`:

```python
@app.command()
async def online(context: interactions.Context) -> None:
    """Count who is online."""
    guild = await context.fetch_guild()
    guild = await guild.fetch(with_counts=True)
    count = guild.approximate_presence_count
    await context.respond(f"About {count} people are online.")
```

Your bot can set its own status without this intent. See [The bot](bot.md#show-what-the-bot-is-doing).

## Ask for less

Each event costs your computer a little work. A bot with only slash commands can turn off everything except the servers:

```python
app = bot.Bot(token, intents=intents.Intents.GUILDS)
```

If you turn off too much, Phobos notices it. It compares the intents with your functions, and if one of them would never be called, the bot does not start.

You can start from either side. `|` adds an intent, and `& ~` takes one away:

```python
quiet = intents.UNPRIVILEGED & ~intents.Intents.GUILD_MESSAGE_TYPING
```

If you make the [gateway client](bot.md#use-a-client-of-your-own) yourself, the intents belong there and not into the bot.

## Which intent brings which event

| Intent | Events |
| --- | --- |
| `GUILDS` | servers, roles, channels, threads and stages: `GuildCreate`, `GuildRoleCreate`, `ChannelCreate`, `ThreadCreate`, `StageInstanceCreate` and their relatives, `ChannelPinsUpdate`, `VoiceChannelStatusUpdate`, `VoiceChannelStartTimeUpdate` |
| `GUILD_MEMBERS` | `GuildMemberAdd`, `GuildMemberUpdate`, `GuildMemberRemove`, `ThreadMembersUpdate` |
| `GUILD_MODERATION` | `GuildBanAdd`, `GuildBanRemove`, `GuildAuditLogEntryCreate` |
| `GUILD_EXPRESSIONS` | `GuildEmojisUpdate`, `GuildStickersUpdate`, and all about the soundboard |
| `GUILD_INTEGRATIONS` | `GuildIntegrationsUpdate`, `IntegrationCreate`, `IntegrationUpdate`, `IntegrationDelete` |
| `GUILD_WEBHOOKS` | `WebhooksUpdate` |
| `GUILD_INVITES` | `InviteCreate`, `InviteDelete` |
| `GUILD_VOICE_STATES` | `VoiceStateUpdate`, `VoiceChannelEffectSend` |
| `GUILD_PRESENCES` | `PresenceUpdate` |
| `GUILD_MESSAGES`, `DIRECT_MESSAGES` | `MessageCreate`, `MessageUpdate`, `MessageDelete`. In servers also `MessageDeleteBulk` |
| `GUILD_MESSAGE_REACTIONS`, `DIRECT_MESSAGE_REACTIONS` | `MessageReactionAdd`, `MessageReactionRemove` and their relatives |
| `GUILD_MESSAGE_TYPING`, `DIRECT_MESSAGE_TYPING` | `TypingStart` |
| `GUILD_MESSAGE_POLLS`, `DIRECT_MESSAGE_POLLS` | `MessagePollVoteAdd`, `MessagePollVoteRemove` |
| `GUILD_SCHEDULED_EVENTS` | `GuildScheduledEventCreate` and its relatives |
| `AUTO_MODERATION_CONFIGURATION` | `AutoModerationRuleCreate`, `AutoModerationRuleUpdate`, `AutoModerationRuleDelete` |
| `AUTO_MODERATION_EXECUTION` | `AutoModerationActionExecution` |
| `MESSAGE_CONTENT` | no events. It fills the messages |

Discord's code calls a server a guild. So `GUILD_MESSAGES` are the messages in servers, and `DIRECT_MESSAGES` are those that people send to the bot alone.

All other events always come, for example `Ready` and `InteractionCreate`. Two events come without their intent if they are about the bot itself: `GuildMemberUpdate`, and with `GUILDS` also `ThreadMembersUpdate`.

Your program can look into this table too. [`intents.find_intents`][phobos.intents.find_intents] takes Discord's name of an event:

```python
print(intents.find_intents("TYPING_START"))
```

An intent is not a permission in the server. The bot still sees only the channels that its roles may see. And for `GuildAuditLogEntryCreate`, it needs the permission View Audit Log as well.

## When your bot gets big

As long as fewer than 10,000 different people can see your bot, you turn the privileged intents on and off as you like. These people are counted in all servers of the bot together. Above that number, Discord wants to know why you need each one:

- Discord tells you in the portal. From then on, you have 90 days to apply. After that, your bot loses these intents, until you apply and Discord agrees.
- While Discord is looking at it, the bot keeps its intents and works as before.
- You have to apply again every year.

So use the smallest set from the start. "Maybe I need it later" is no reason that Discord accepts. Its [guide for the review](https://docs.discord.com/developers/gateway/getting-started-with-privileged-intent-review) shows what to write.

## What goes wrong

### `Discord closed the gateway with 4014. The bot may not use one of these intents: MESSAGE_CONTENT.`

Your code asks for an intent that is off in the portal. Turn it on, as [above](#turn-on-a-privileged-intent). Check that you have opened the right app, because the token belongs to one app only. If your bot is big, Discord may have taken the intent away. Then the portal has a message for you.

### `welcome would never hear GuildMemberAdd. Write intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS, and turn it on in Discord's developer portal.`

Your function waits for an event that can never come with these intents. The text says what to write. Do not forget the portal, or the next error is the one above.

### `Without the intent GUILD_MEMBERS, count hears GuildMemberUpdate only for the bot itself.`

This is a warning in the log, and the bot starts anyway. If you want to hear about other members, add the intent.

### The text of every message is empty

The bot has no `MESSAGE_CONTENT`. The event comes anyway, so there is no error. The same is true for `embeds` and `attachments`.

### `Without the intent MESSAGE_CONTENT, a command with the prefix works only in direct messages.`

The bot has a `prefix`, but it cannot read what people write. Add the intent, or let people [mention the bot](chat-commands.md#without-message_content) instead.

--8<-- "help.md"

## Next

- [Events](events.md) shows how to hear what the intents bring.
- [Chat commands](chat-commands.md) needs `MESSAGE_CONTENT` most of all.
- [The gateway](../how-it-works/gateway.md#why-the-intents-are-one-number) explains why you join intents with `|`.
