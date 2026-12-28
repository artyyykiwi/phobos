# Reference

Every public class and function of Phobos, with all of its fields and arguments. To learn how to use them, start with the [tutorial](../tutorial/first-bot.md) or the guides.

The names here are the names in your code. Import the part, and write its name in front:

```python
from phobos import models

NOBODY = models.Snowflake(0)
```

## The parts

| Part | What it does |
| --- | --- |
| [`bot`](bot.md) | Puts all the others together |
| [`interactions`](interactions.md) | The `context` that your commands and buttons get |
| [`commands`](commands.md) | Slash commands, chat commands and right clicks |
| [`components`](components.md) | Buttons, menus, forms and pages |
| [`layouts`](layouts.md) | Messages, embeds, layouts and polls that you send |
| [`listeners`](listeners.md) | Functions and classes that hear events |
| [`chat`](chat.md) | The same commands as `!name` in a message |
| [`tasks`](tasks.md) | Timers |
| [`plugins`](plugins.md) | Features that load and reload while the bot runs |
| [`gateway`](gateway.md) | The connection that brings events |
| [`restful`](restful.md) | Everything that a bot can ask of Discord, webhooks, and calls for a person |
| [`intents`](intents.md) | Which events Discord sends |
| [`permissions`](permissions.md) | What people and bots may do |
| [`endpoint`](endpoint.md) | Commands and events over HTTP |
| [`oauth`](oauth.md) | Log in with Discord, and the tokens of people |
| [`sharding`](sharding.md) | Several connections for one big bot |
| [`voice`](voice.md) | Sound in a voice channel |
| [`audio`](audio.md) | Sound files |
| [`cache`](cache.md) | What the bot remembers |
| [`settings`](settings.md) | Settings from a TOML file |
| [`testing`](testing.md) | Tests without Discord |
| [`errors`](errors.md) | Everything that Phobos raises |
| [`logs`](logs.md) | A log that is easy to read |
| [`hooks`](hooks.md) | Checks, limits, and code around commands |
| [`shared`](shared.md) | Values that every function can ask for |
| [`markdown`](markdown.md) | Text that people wrote, times, links and code in a message |
| [`options`](options.md) | The options of commands, for people who write tools |
| [`signatures`](signatures.md) | How Phobos reads your functions, for people who write tools |
| [`callables`](callables.md) | Whether a function can be called, for people who write tools |

## Events and models

An event tells you what happened. A model is an object that Discord sends, such as a message or a role. Discord calls a server a guild, so its class is `models.Guild`.

| Events | Models |
| --- | --- |
| [Message events](events/messages.md) | [Message models](models/messages.md) |
| [Server events](events/guilds.md) | [Server models](models/guilds.md) |
| [Channel events](events/channels.md) | [Channel models](models/channels.md) |
| [User events](events/users.md) | [User models](models/users.md) |
| [Moderation events](events/moderation.md) | [Moderation models](models/moderation.md) |
| [App events](events/applications.md) | [App models](models/applications.md) |
| [Connection events](events/connection.md) | [Component models](models/components.md) |
| [All events](events/index.md) | [Emojis, stickers and sounds](models/expressions.md) |
| | [Game models](models/games.md) |
| | [Basic models](models/basics.md) |

## How to read an entry

- A class shows its fields first and its methods after them. A line that starts with "From" names what it has from another class.
- `async` beside a name means that you write `await` in front of the call.
- A line such as `Bot(token, ...)` below the name of a class shows how to make one. If there is no such line, the fields are the arguments, and each one needs its name, as in `models.Button(label="Yes")`. Only what you build to send lets the first ones stand without it, as in `layouts.Message("Hi")`.
- An argument after the `*` needs its name, as in `create_guild_role(guild_id, name="Pilots")`.
- `= None` or another value means that you can leave the argument out. `= ...` means the same, for a value that is too long to show.
- `Maybe[str] = UNSET` means the same. Without the argument, nothing changes, or Discord chooses. `None` is different: it deletes what is there.
