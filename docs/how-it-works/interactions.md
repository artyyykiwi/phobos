# Interactions

Somebody uses a command, clicks a button, picks something from a menu or sends a form. Discord calls each of these an interaction, and tells your bot about it. This page explains what Discord sends, how the answer gets back to the person, and why there is so little time.

To write commands and buttons, you need only the guides to [commands](../guides/commands.md) and [components](../guides/components.md).

## From the finger to the answer

Ada writes `/roll` in Discord and presses Enter. Time goes from top to bottom:

<figure class="diagram">
--8<-- "docs/assets/diagrams/interaction.svg"
</figure>

1. Ada's app sends the command to Discord. It does not talk to your bot, and your bot never talks to the app.
2. Discord makes an interaction of it, gives it an ID and a token, and sends it to your bot. From this moment on, the clock runs: the first answer must come within three seconds.
3. Phobos looks for the command and calls your function.
4. Your function calls `context.respond(...)`. This is [a REST call](rest.md) to Discord.
5. Discord shows the message to Ada.

The question comes in through one door and the answer goes out through another. The interaction usually arrives over [the gateway](gateway.md), but Discord does not take answers there.

## The five kinds

Each kind has a number and a name. In Phobos, you find both in [`models.InteractionType`][phobos.models.InteractionType].

1. `PING`: Nobody did anything. It is [only a test](#how-to-know-that-it-is-really-discord).
2. `APPLICATION_COMMAND`: Somebody used a command.
3. `MESSAGE_COMPONENT`: Somebody clicked a button, or picked from a menu.
4. `APPLICATION_COMMAND_AUTOCOMPLETE`: Somebody is [still typing](#suggestions-while-somebody-types) a command.
5. `MODAL_SUBMIT`: Somebody sent a form, which Discord calls a modal.

## What is in an interaction

This is what your bot gets when Ada uses `/roll` and enters 20 for the option `sides`. The real thing has more fields, for example the whole channel:

```json
{
    "id": "1588346014924939267",
    "application_id": "10",
    "type": 2,
    "token": "aW50ZXJhY3Rpb24",
    "guild_id": "1",
    "channel_id": "2",
    "member": {
        "user": {"id": "4", "username": "ada"},
        "roles": ["11", "12"],
        "permissions": "101376"
    },
    "app_permissions": "2048",
    "locale": "en-US",
    "data": {
        "id": "30",
        "name": "roll",
        "type": 1,
        "options": [{"name": "sides", "type": 4, "value": 20}]
    }
}
```

The first `type` is a number from the list above. Inside of `data`, the numbers mean something else: there, 1 is a slash command, and 4 is an option for whole numbers.

| Field | What it says, and where Phobos has it |
| --- | --- |
| `member` | Who did it: `context.user`. In direct messages, the field is called `user`. |
| `guild_id` | In which server: `context.guild_id`. Guild is Discord's word for a server. |
| `channel_id` | In which channel: `context.channel_id` |
| `permissions` | What this person may do in this channel, [already added up](ids-and-permissions.md): `await context.fetch_permissions()` |
| `app_permissions` | What your bot may do there. [Here is how you read it](ids-and-permissions.md#what-phobos-has-for-it). |
| `data` | The command and its options, or the button. Your function gets them as its parameters. |
| `token` | The key for the answer. Phobos keeps it for you. |

All of it comes together, so a command needs no other call to know who asked and what they may do. It also needs no [intent](../guides/intents.md). A bot without any intents still gets every command and every click.

Phobos turns the JSON into the event [`events.InteractionCreate`][phobos.events.InteractionCreate]. Commands and buttons get a `context` instead, which can also answer.

## The token and its 15 minutes

Every interaction has a token of its own. It is not the token of your bot. It is a key that fits only this one conversation, and only for a while:

| When | What the token can do |
| --- | --- |
| in the first 3 seconds | give the first answer |
| up to 15 minutes | change or delete that answer, send more messages, and change those |
| after that | nothing |

If the first answer does not come within 3 seconds, the token stops working at once.

Whoever has the token can answer. So it never appears in the log, and Phobos does not send the token of your bot with these calls. The answers do not count for [the 50 calls a second](rest.md#the-limit-for-the-whole-bot) either.

Work that takes longer than 15 minutes needs another way at its end. Say so first, and write a normal message later. Your bot needs the permission to write in this channel for that:

```python
@app.command()
async def report(context: bot.Context) -> None:
    """Count every message of the server."""
    await context.respond("This takes an hour. I will tell you here.")
    channel = await context.fetch_channel()
    await asyncio.sleep(3600)  # Your slow work.
    await channel.send(f"{context.user} It is done.")
```

If the bot stops in this hour, the work is lost. [Once, but later](../guides/timers.md#once-but-later) shows how work can go on after a restart.

## The first answer

The first answer is special. There is exactly one, and its number says what kind it is:

| Number | What happens, and who sends it |
| --- | --- |
| 1 | The test is passed. Phobos sends this after [a `PING`](#how-to-know-that-it-is-really-discord). |
| 4 | A message appears: `context.respond(...)` in a command |
| 5 | The person sees that the bot is thinking. The message comes later. Phobos sends this if a command has no answer after 2 seconds. |
| 6 | Nothing. Discord only knows that the bot has seen the click. Phobos sends this after a click. |
| 7 | The message with the button changes: `context.update(...)` |
| 8 | Suggestions appear below the option. They come from your function for suggestions. |
| 9 | A form opens: `context.open_form(...)` |

There are two more: 10 is an old one that nobody should use, and 12 starts an activity, which is a game or an app inside of Discord.

This is the first answer to `/roll`, as it goes to Discord. There is no `Authorization` in it, because the token stands in the path:

```text
POST /api/v10/interactions/1588346014924939267/aW50ZXJhY3Rpb24/callback HTTP/1.1
Content-Type: application/json

{"type":4,"data":{"allowed_mentions":{"parse":["users"]},"content":"You rolled 6."}}
```

After a click, `context.respond(...)` makes two calls: first number 6, and then a new message. So the message with the button stays free, and you can still change it.

After the first answer, other paths are used. They start with `/webhooks`, then come the ID of the application and the token. You do not have to think about it. You can call `context.respond(...)` several times within the 15 minutes, and Phobos finds the right way.

There is one limit. People can install an app only for themselves, and then use it in servers that do not have it. There, Discord takes at most 5 more messages after the first answer.

## Thinking

Three seconds are short. A slow website or a big database can take longer. For this there is number 5: "I have seen it, wait for me." The person sees that the bot is thinking, and you have the full 15 minutes.

Phobos does this by itself. The left side of the drawing is the time since the interaction arrived:

<figure class="diagram">
--8<-- "docs/assets/diagrams/thinking.svg"
</figure>

These are the calls of a command that needs 3.2 seconds, from a real run. The second one is shorter here than in truth:

```text
2.0 s  POST  /interactions/1588346014924939267/***/callback  {"type": 5}
3.2 s  PATCH /webhooks/10/***/messages/@original  {"content": "You rolled 20."}
```

Why after two seconds, and not at the last moment? The call itself needs time to travel. Why not at once? A fast answer looks better without it, and some answers are only possible as the first one. A form is one of them. So open a form before any slow work:

```python
@app.form(
    "report",
    "Report a problem",
    fields={"text": components.TextField("What happened?", long=True)},
)
async def take_report(context: bot.Context, text: str) -> None:
    await asyncio.sleep(5)  # Slow work is fine here.
    await context.respond("Thank you.")


@app.command()
async def problem(context: bot.Context) -> None:
    """Tell us what does not work."""
    await context.open_form(take_report.build())
```

After a click on a button, nobody sees "thinking". Phobos sends number 6, the message stays as it is, and you can still change it later.

!!! warning "Some code stops the clock of Phobos too"

    `time.sleep(5)` stops the whole program for five seconds, and nothing else can run, also not "thinking". Use `await asyncio.sleep(5)`. For slow code without `await`, use `await asyncio.to_thread(function)`.

## Private answers

An answer can be private. Then only the person who asked sees it. Discord's word for it is ephemeral, which means that it does not last. It is one bit in the message, with the value 64:

```python
await context.respond("Only you can read this.", private=True)
```

```text
{"type":4,"data":{"allowed_mentions":{"parse":["users"]},"content":"Only you can read this.","flags":64}}
```

Nobody can change later who sees a message, and "thinking" is already a message. What if a command is slow, everybody sees "thinking", and then the answer is private? Phobos deletes the public message first, and then sends a private one. So nothing leaks, but others see that something was there.

If all answers of a command are private, say it from the start. Then "thinking" is private too:

```python
@app.command(ephemeral=True)
async def balance(context: bot.Context) -> None:
    """See how many coins you have."""
    await context.respond("You have 12 coins.")
```

## A place for data in every button

A button does not know why it is there. When somebody clicks it, Discord sends back one text that you have given it, the `custom_id`. It can have up to 100 characters.

Many programs write only a name into it, and remember the rest in memory. After a restart the memory is empty, and the button is dead. So Phobos puts the data itself into the `custom_id`. The message then carries all that its button needs, for years:

```python
class Vote(models.Model, frozen=True, kw_only=True):
    film: int
    stars: int


@app.button("vote", "Five stars", Vote)
async def vote(context: bot.Context, state: Vote) -> None:
    """Take one vote."""
    await context.respond(f"{state.stars} stars for film {state.film}.")


custom_id = vote.build(Vote(film=7, stars=5)).custom_id
assert custom_id == "vote~YgWBaJIHBQ"
```

`assert` stops a program if the thing behind it is not true. So the last line says: this is the text that Discord keeps for you.

You can take it apart. Before the `~` stands the name, and Phobos finds your function with it. After it stand a few bytes, written in letters that are safe everywhere:

```python
name, data = "vote~YgWBaJIHBQ".split("~")
raw = base64.urlsafe_b64decode(data + "==")
assert raw.hex(" ") == "62 05 81 68 92 07 05"
```

| Bytes | What they are |
| --- | --- |
| `62 05 81 68` | A sum over the names of the fields. If you rename a field, the sum does not fit any more. Then the person reads that the button is out of date, and no value ends up in the wrong place. |
| `92` | A list of two values follows. |
| `07` | the film |
| `05` | the stars |

The values are written in [MessagePack](https://msgpack.org/), which is like JSON in very few bytes.

You see that nothing is encrypted. So a `custom_id` is no place for secrets. And everybody who sees a button can click it. If it belongs to one person, `only_for` writes their ID into it:

```python
mine = vote.build(Vote(film=7, stars=5), only_for=80351110224678912)
assert mine.custom_id == "vote@AR126LZAEAAYgWBaJIHBQ"
```

Now there is a `@` after the name. The next 11 letters are the ID, and the same data as before follows. Phobos compares the ID with the person who clicked before any of your code runs. Whoever is not this person reads "This is not for you." [A button that remembers](../guides/components.md#a-button-that-remembers) shows more.

## Suggestions while somebody types

An option can ask your bot for ideas while the person is still typing. Each question is an interaction of its own, with the number 4. It holds what is written so far. The field with `focused` is the one that the person is in:

```json
{
    "type": 4,
    "data": {
        "id": "31",
        "name": "play",
        "type": 1,
        "options": [
            {
                "name": "song",
                "type": 3,
                "value": "moonl",
                "focused": true
            }
        ]
    }
}
```

The answer has the number 8 and at most 25 suggestions. There is no "thinking" here, so your function has to be fast.

Suggestions are only an offer. The person can ignore them and enter something else. So the command itself must check what it gets. Other options that the person has filled in come along too, but some can still be missing. The guide shows [how you write the function](../guides/commands.md#suggest-while-someone-types).

## How commands get to Discord

When Ada types `/`, her app shows a list at once. Your bot is not asked for it. The list lies at Discord, so your bot has to upload it first. This is the upload for `/roll`:

```text
PUT /applications/10/commands

[{"type":1,"name":"roll","description":"Roll a die","options":[{"type":4,"name":"sides","description":"How many"}]}]
```

This one call replaces the whole list. Phobos makes it when the bot has connected, and again when a plugin brings or removes a command. As long as the bot runs and nothing changes, it sends nothing more.

A few things follow from this:

- **The list stays when the bot is off.** People still see your commands, but nobody answers.
- **A bot without commands uploads nothing.** Another program may have uploaded some, and Phobos leaves them alone. So if you delete the last command from your code, it stays in Discord. To remove it, call `await app.upload_commands()` once, after the bot has connected.
- **The command of an activity stays.** An app can have an activity, such as a game inside of Discord. Then Discord makes a command that opens it, and refuses a list without that command. So Phobos asks for it, and sends the list again with it.
- **A command can look old for a moment.** Every app keeps a copy of the list. If somebody uses a copy that is out of date, Discord notices, refuses it and lets the app load the new list.
- **There are limits.** An app can have 100 slash commands, 15 commands for a right click on a person and 15 for a right click on a message. It can make 200 new commands a day in each server. Commands that exist already do not count, so you can restart your bot as often as you like.
- **A command can belong to one server.** Then only that server has it, and a change is visible at once. This is good for trying things out. Phobos uploads the commands of a bot for all servers. For one server there is [`rest.bulk_overwrite_guild_application_commands`][phobos.restful.RESTClient.bulk_overwrite_guild_application_commands], and the guide has [an example](../guides/commands.md#when-discord-gets-your-commands).

## Over the gateway or over HTTP

There are two ways to get interactions, and an app uses only one of them at a time.

| | Gateway | HTTP |
| --- | --- | --- |
| Who starts it | Your bot connects to Discord. | Discord calls your web server. |
| What you need | only the token | an address that everybody can reach, with `https` |
| What you get | interactions and all other events | only interactions |

In Phobos, [`bot.Bot`][phobos.bot.Bot] is for the gateway, and [`endpoint.InteractionEndpoint`][phobos.endpoint.InteractionEndpoint] is for HTTP.

You choose HTTP by writing an address into the field "Interactions Endpoint URL" in the settings of your app. As long as the field is empty, everything comes over the gateway.

### How to know that it is really Discord

The address of a web server is public. Anybody can send something there and claim to be Discord. So Discord signs every request. A signature is like a stamp that only one person has, but everybody can check.

Discord has a secret key for your app, and you get the public key that belongs to it. It stands in the settings of the app. Every request has two extra headers:

| Header | What it holds |
| --- | --- |
| `X-Signature-Timestamp` | the time |
| `X-Signature-Ed25519` | the stamp for the time and the body together. Ed25519 is the name of the method. |

This program plays both sides. It makes a pair of keys, stamps a `PING` like Discord does, and then changes one digit of it:

```python title="stamp.py"
import asyncio

from nacl import signing

from phobos import endpoint
from phobos import events


async def ignore(event: events.InteractionCreate) -> None:
    """Would answer commands. A `PING` never gets here."""


async def main() -> None:
    """Sends one real request and one forged one."""
    secret_key = signing.SigningKey.generate()
    public_key = secret_key.verify_key.encode().hex()
    door = endpoint.InteractionEndpoint(public_key, ignore)

    time = "1798761600"
    body = b'{"type": 1}'
    stamp = secret_key.sign(time.encode() + body).signature.hex()

    print(await door.handle(body, stamp, time))
    print(await door.handle(b'{"type": 2}', stamp, time))


asyncio.run(main())
```

It needs `pynacl`, a package that can check such stamps. Phobos brings it if you ask for its extra `http`. Run this in the folder of your bot:

=== "uv"

    ```bash
    uv add "phobos-discord[http]"
    ```

=== "pip"

    ```bash
    pip install "phobos-discord[http]"
    ```

Then start the program with `uv run stamp.py`. It prints:

```text
(<HTTPStatus.OK: 200>, b'{"type":1}')
(<HTTPStatus.UNAUTHORIZED: 401>, b'')
```

The first request is real, so Phobos answers it as Discord wants it: with the status 200 and `{"type":1}`. The second one does not fit its stamp, and gets a 401.

Discord tests this when you save the address, and again from time to time. On purpose, it also sends requests with a wrong signature. If your server accepts one, Discord removes the address from your app and writes to you.

And how does a command get its answer here? Discord would take it as the reply to its own request. But Phobos cannot know if your code needs one second or ten. So it replies at once with the status 202, which only means "got it". The real answer follows as a REST call, the same as over the gateway. That is why one command works in both ways.

One thing is different: only `bot.Bot` uploads the commands by itself. Without it, you do that with [`rest.set_commands`][phobos.restful.RESTClient.set_commands]. The guide [Commands over HTTP](../guides/http-endpoint.md) shows a whole program.

## If an answer gets lost

What if the connection breaks after your bot has sent the first answer? Phobos cannot know if it has arrived. But here a second try is safe. Discord takes only one first answer, and refuses another one with the code 40060. When Phobos sees this code on a second try, it knows that the first one had arrived.

A new message after the first answer does not have this protection. So Phobos does not try it again. If the connection breaks, you get an [`errors.UnreachableError`][phobos.errors.UnreachableError] at once, and if Discord has trouble, an [`errors.ServerError`][phobos.errors.ServerError]. One message that is missing is better than one that comes twice.

## What goes wrong

### Discord says that the app did not respond

No first answer came within three seconds.

- Does the bot run? The list of commands is there also when it does not.
- Does something stop the whole program, such as `time.sleep` or a library without `await`?
- Has somebody written an address into the field "Interactions Endpoint URL"? Then no interaction comes over the gateway any more.

### `404, code 10062. Unknown interaction.`

The answer came too late, and the token was dead already. The computer may be overloaded, or something has stopped the whole program for a while.

### `400, code 40060. Interaction has already been acknowledged.`

There was a first answer already. Most of the time, the same bot runs twice, for example on your computer and on a server. Then both can get the interaction, and one of them is faster. Stop one.

### `401, code 50027. Invalid Webhook Token.`

The 15 minutes are over. Send a normal message, as in [the example above](#the-token-and-its-15-minutes).

### `A form must be the first answer, and there is one already.`

Your code has answered before, or it was slow and Phobos has already said "thinking". Open the form first, and do the slow work when it comes back.

### The log says `ended without an answer, so Phobos sent 'Done.'`

Your command has finished, but it never called `context.respond(...)`. Often only the `await` in front of it is missing.

### `Phobos refused a request with a wrong signature.`

Now and then this is Discord's own test. If it happens with every request, the public key belongs to another app, or your web server changes the body before Phobos sees it.

--8<-- "help.md"

## Next

- [IDs and permissions](ids-and-permissions.md) explains the numbers in an interaction.
- [Buttons, menus and forms](../guides/components.md) shows all that you can do with them.
- [Commands over HTTP](../guides/http-endpoint.md) is about bots without a gateway.
