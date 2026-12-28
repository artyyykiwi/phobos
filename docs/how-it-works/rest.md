# REST calls and their limits

Discord tells your bot what happens over [the gateway](gateway.md). When your bot wants something from Discord, such as sending a message, it makes a call. This page follows one call from your line of code to the bytes on the network. Then it explains how many calls are allowed, and what happens when one gets lost.

You do not need this page to write a bot, because Phobos does all of it for you. [REST calls](../guides/rest.md) shows how to use the calls.

## A question and an answer

A call works like opening a website. Your program connects to `discord.com`, sends one question and gets one answer. The language for this is HTTP, the same one that your browser speaks. An API is what one program offers to other programs, and one that works like this is called a REST API. So people say REST when they mean these calls.

A question has four parts:

| Part | What it says | Example |
| --- | --- | --- |
| Method | what to do | `POST` |
| Path | with what | `/channels/2/messages` |
| Headers | who asks, and how to read the rest | `Authorization: Bot ...` |
| Body | the data, if there is any | `{"content": "Hello"}` |

Discord uses five methods. Remember that `POST` is special, because it matters [when an answer gets lost](#what-phobos-tries-again).

| Method | What it does | Example |
| --- | --- | --- |
| `GET` | reads, and changes nothing | read old messages |
| `POST` | makes something new | send a message |
| `PUT` | puts something in its place, whatever was there | upload the commands |
| `PATCH` | changes a part of something | edit a message |
| `DELETE` | removes something | delete a message |

## See the bytes of a call

In a bot, sending a message is one line:

```python
await rest.send_message(channel_id, "Hello")
```

What does Discord get when this line runs? The next program shows it. It starts a tiny server on your own computer and sends the message there. So it needs no bot, no real token and no internet:

```python title="look.py"
import asyncio

from phobos import restful

LOSE_THE_FIRST = False  # Change this later, further down the page.
ANSWER = b"""{
    "id": "1588346014924939267",
    "channel_id": "2",
    "content": "Hello",
    "author": {"id": "1", "username": "look", "bot": true}
}"""
calls: list[bytes] = []


async def receive(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter
) -> None:
    """Prints one call and answers it, like a very small Discord."""
    head = await reader.readuntil(b"\r\n\r\n")
    size = int(head.split(b"Content-Length: ")[1].split()[0])
    body = await reader.readexactly(size)
    print((head + body).decode(), end="\n\n")
    calls.append(body)
    if len(calls) > 1 or not LOSE_THE_FIRST:
        writer.write(b"HTTP/1.1 200 OK\r\n")
        writer.write(b"Content-Length: %d\r\n\r\n" % len(ANSWER))
        writer.write(ANSWER)
    writer.close()


async def main() -> None:
    """Sends one message to this computer, not to Discord."""
    server = await asyncio.start_server(receive, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    url = f"http://127.0.0.1:{port}/api/v10"
    async with server, restful.RESTClient("my-token", url=url) as rest:
        message = await rest.send_message(2, "Hello")
        print("The new message has the ID", message.id)


asyncio.run(main())
```

Save it in the folder of your bot, because Phobos is installed there. If you have no such folder yet, do [the first two steps of Your first bot](../tutorial/first-bot.md#1-install-uv). Then start it with `uv run look.py`. This is the whole call, and nothing is left out:

```text
POST /api/v10/channels/2/messages HTTP/1.1
Host: 127.0.0.1:32769
User-Agent: DiscordBot (https://github.com/artyyykiwi/phobos, 0.0.3)
Authorization: Bot my-token
Accept: */*
Accept-Encoding: gzip, deflate
Content-Length: 112
Content-Type: application/json

{"allowed_mentions":{"parse":["users"]},"content":"Hello","nonce":"WkKP1QNbjG6Iy78CzVwyLA","enforce_nonce":true}

The new message has the ID 1588346014924939267
```

On your computer, the number behind `Host` and the `nonce` are different, because they are new each time. Python 3.14 also writes `zstd` behind `Accept-Encoding`.

The first line has the method, the path and the version of HTTP. Below it are the headers, one on each line:

| Header | What it is for |
| --- | --- |
| `Host` | The server. With the real Discord it is `discord.com`. |
| `User-Agent` | Which program calls. Discord may block programs that do not say it. |
| `Authorization` | The token. HTTP remembers nothing from call to call, so every call brings it again. |
| `Accept` | Which kinds of answer the program can read: all. |
| `Accept-Encoding` | How the answer may be compressed, to make it smaller. |
| `Content-Length` | How many bytes the body has. |
| `Content-Type` | What the body is, here [JSON](https://www.json.org/), a way to write data as text. |

Then comes an empty line, and then the body. It holds more than your text:

- `allowed_mentions` says who can get a ping from this message. Without it, Discord pings everybody whom the text mentions, also `@everyone` if the bot has the right for that. Phobos writes it into every message, and allows only pings of single people. [Whom a message pings](../guides/layouts.md#whom-a-message-pings) shows how to allow more.
- `nonce` and `enforce_nonce` make sure that [no message is sent twice](#why-a-message-is-not-sent-twice).

The answer has the same form: a line with the result, headers, an empty line, and a body in JSON. Here the body is the new message. Phobos reads it and gives it to you as a [`models.Message`][phobos.models.Message].

With the real Discord, the address starts with `https`. The `s` stands for secure: your computer encrypts everything before it leaves, also the path and the token. People on the way see that you talk to `discord.com`, but not what you say.

### The version

`v10` in the path is the version of Discord's API. When Discord has to change something that would break programs, it makes a new version, and the old one goes on for some time. Phobos speaks version 10, the newest. A path without a version gets a very old one, so Phobos always writes it.

### The token, and when Phobos leaves it out

The word `Bot` in front of the token says whose token it is. A program can also call with the token of a person who has allowed that, and then the word is `Bearer`. [How the login works](login.md) shows where such a token comes from.

Some paths have a token of their own. Two examples are a [webhook](../guides/webhooks.md), which is an address for posting into one channel, and an answer to [an interaction](interactions.md). For these calls Phobos leaves out the token of the bot, because nobody needs it there. And it keeps the path itself out of the log, because whoever knows the path can use it:

```text
2026-12-27 01:58:18 DEBUG   phobos.restful   POST /interactions/1/***/callback: 204 after 1 ms
```

### A reason for the audit log

Every server has an audit log. It lists what moderators and bots have changed. Most calls that end up there take a `reason`, and people can read it beside the entry. Deleting somebody's message is an exception: `rest.delete_message` has no `reason`.

This call bans somebody and says why. Guild is Discord's word for a server in its code:

```python
await rest.create_guild_ban(guild_id, user_id, reason="Spam in the café")
```

The reason travels in a header. A header takes only simple letters, so Phobos writes everything else as `%` and a number. Here each space becomes `%20`, and the `é` becomes `%C3%A9`:

```text
PUT /api/v10/guilds/1/bans/4 HTTP/1.1
X-Audit-Log-Reason: Spam%20in%20the%20caf%C3%A9
```

A reason has up to 512 characters. Discord keeps the entries for 45 days.

### Files

[Files and pictures](../guides/layouts.md#files-and-pictures) shows how you send one. Here is what leaves your computer. A picture is not text, so it does not fit into JSON. A call with files has a body of several parts, one after the other. It is the same form that a browser uses when you upload something. This is the body of a message with the text `The map` and a small file:

```text
--8701b0ef168e4db4bc8ed846b3ac4a23
Content-Type: application/json
Content-Disposition: form-data; name="payload_json"

{"allowed_mentions":{"parse":["users"]},"content":"The map","attachments":[{"id":0,"filename":"map.txt"}],"nonce":"REdy89BDDt-0K05Ig4N-jg","enforce_nonce":true}
--8701b0ef168e4db4bc8ed846b3ac4a23
Content-Type: application/octet-stream
Content-Disposition: form-data; name="files[0]"; filename="map.txt"

North is up.
--8701b0ef168e4db4bc8ed846b3ac4a23--
```

The long line with the dashes separates the parts. Phobos makes it up for each call. The part `payload_json` is the message, and `files[0]` is the file with `"id":0` in its list.

A file can have 20 MiB, or more in servers with boosts. A whole message can have 25 MiB. MiB is a megabyte in the way computers count: 1,048,576 bytes.

## What comes back

The first line of the answer has a number, the status. The first digit already says a lot: 2 is good, 4 means that the call was wrong, and 5 means that Discord has trouble.

| Status | What it means, and what you get from Phobos |
| --- | --- |
| 200, 201 | It worked. You get the result. |
| 204 | It worked, and there is nothing to say. You get `None`. |
| 400 | Something in the data is wrong: [`errors.HTTPError`][phobos.errors.HTTPError] |
| 401 | The token is wrong: [`errors.UnauthorizedError`][phobos.errors.UnauthorizedError] |
| 403 | The bot may not do this: [`errors.ForbiddenError`][phobos.errors.ForbiddenError] |
| 404 | It does not exist: [`errors.NotFoundError`][phobos.errors.NotFoundError] |
| 429 | There were too many calls. A bot gets no error, [only a wait](#when-a-call-is-refused-anyway). [Calls for a person](../guides/people.md#limits) raise an error if that takes more than ten seconds. |
| 500 to 599 | Discord has trouble: [`errors.ServerError`][phobos.errors.ServerError]. Before that, Phobos [tries some calls again](#what-phobos-tries-again). |

When something is wrong, Discord explains it in the body. If you try to make a channel without a name, this comes back:

```json
{
    "code": 50035,
    "message": "Invalid Form Body",
    "errors": {
        "name": {
            "_errors": [
                {
                    "code": "BASE_TYPE_REQUIRED",
                    "message": "This field is required"
                }
            ]
        }
    }
}
```

Phobos turns this into one sentence that also names the call:

```text
POST /guilds/1/channels: 400, code 50035. Invalid Form Body: name: This field is required.
```

The `code` is Discord's own number for the problem. It is more exact than the status. A 404 can mean that the channel is gone (10003) or only the message (10008). Your program can ask for it:

```python
try:
    await rest.edit_message(channel_id, message_id, "New text")
except errors.NotFoundError as error:
    if error.code == 10008:
        await rest.send_message(channel_id, "New text")
```

## Why there are limits

Many bots use Discord at the same time. If one of them made far too many calls, all others would have to wait. So Discord limits how fast each bot can call. There is one limit for each kind of call, and one for all calls of a bot together.

### Buckets

Think of a bucket with a few places in it. Every call takes a place. After some seconds the bucket is emptied, and all places are free again. A call that finds no free place is refused.

The drawing shows three calls that start at the top. Each one needs a place in its bucket first, and then a place in the big one for the whole bot.

<figure class="diagram">
--8<-- "docs/assets/diagrams/buckets.svg"
</figure>

Which calls share a bucket?

- Calls with the same method and the same kind of path do. Editing one message and editing another one is the same kind.
- But every channel, every server and every webhook has buckets of its own. When you have sent too much in one channel, you can still send in the next one.
- Sometimes Discord puts several kinds of calls into one bucket. Nobody can guess that, so nearly every answer names the bucket.

How many places are there? Discord does not publish a list, and it asks everybody not to write such numbers into programs, because they can change at any time. Instead, nearly every answer says how full the bucket is.

### The headers of a limit

These lines stand in the answer to a call:

```text
X-RateLimit-Bucket: 9d3e1c07
X-RateLimit-Limit: 5
X-RateLimit-Remaining: 4
X-RateLimit-Reset: 1798324068.388
X-RateLimit-Reset-After: 2.000
```

| Header | What it says |
| --- | --- |
| `X-RateLimit-Bucket` | The name of the bucket. The channel or the server is not part of it. |
| `X-RateLimit-Limit` | How many places it has. |
| `X-RateLimit-Remaining` | How many are free now. |
| `X-RateLimit-Reset` | When all are free again, in seconds since the start of 1970. |
| `X-RateLimit-Reset-After` | The same, but in seconds from now. |

Why is the time there twice? The clock of your computer can be wrong. So Phobos waits for the seconds in `Reset-After`, and uses `Reset` only to see if two answers talk about the same moment.

A few answers have no such headers. Then the call has no bucket, or Discord does not tell.

### Seven messages at once

What happens when a bot sends more than the bucket allows? Here it sends seven messages at the same moment:

```python
await asyncio.gather(
    *(rest.send_message(channel_id, f"Part {n}") for n in range(1, 8))
)
```

Let us say that the bucket has 5 places and is emptied after 5 seconds. These times are from a test on one computer. With the real Discord, each step takes a little longer.

| Time | What happens |
| --- | --- |
| 0.00 s | Message 1 leaves alone. Phobos does not know this bucket yet, so the others wait for what it learns. |
| 0.01 s | The answer is here: 5 places, 4 free. Messages 2 to 5 leave together. |
| 0.01 s | The bucket is full. Phobos does not even try message 6. |
| 5.01 s | The time is over. Messages 6 and 7 leave. |

Discord has refused nothing here. In the log you see only this:

```text
2026-12-27 01:57:55 INFO    phobos.restful   POST /channels/2/messages waits 5.0 s for its limit.
```

Messages 2 to 5 travel at the same time, so nobody promises that they arrive in this order. If the order matters, send them one after the other, each with its own `await`.

### The limit for the whole bot

All calls of a bot together may not be more than 50 in one second. No header tells you how many are left, so Phobos counts them itself. Answers to commands and clicks do not count here. People get them also when the bot is busy with something else.

This limit belongs to the token and not to the program. If you start the same bot twice, both share the 50, but neither knows about the other. If a very large bot needs more, Discord's support can raise the limit.

### When a call is refused anyway

A bot cannot always know that a bucket is full. Another program with the same token may have used it. Some limits belong to one thing in Discord, and all who use it share them. And Discord says that the headers of the calls about a server's emojis can be wrong.

Then the answer has the status 429 and says how long to wait:

```json
{
    "message": "You are being rate limited.",
    "retry_after": 1.2,
    "global": false
}
```

If `global` is true, the limit for the whole bot was hit, and all calls that count for it have to wait. A header called `X-RateLimit-Scope` says whose limit it was: `user` for a bucket of your bot, `global` for the whole bot, and `shared` for a limit that others have used up too.

Phobos waits exactly that long, and calls again. Your code does not notice, but the log says it:

```text
2026-12-27 01:58:05 WARNING phobos.restful   POST /channels/2/messages: too many calls. Waiting 1.20 s.
```

### The block after too many mistakes

There is one more limit, and it is the dangerous one. If 10,000 wrong calls come from one address on the internet within 10 minutes, Discord blocks that address for some time. Then no call from there works any more, also not from your other bots.

Wrong calls are those with the status 401, 403 or 429. A 429 with the scope `shared` does not count, because it is not your fault. Discord also blocks programs that go on using a webhook that is gone (404).

| Status | What Phobos does against it |
| --- | --- |
| 401 | When the token of the bot is wrong, Phobos sends nothing more. Every later call raises the same error at once. |
| 429 | Phobos knows the buckets and waits before it happens. |
| 404 | A [`restful.WebhookClient`][phobos.restful.WebhookClient] stops after the first one. |
| 403 | Phobos cannot know if you want to go on. So this one is your job. |

A loop that goes on after a `ForbiddenError` can make thousands of wrong calls. So stop at the first one:

```python
async def clean(channel_id: int, message_ids: list[int]) -> None:
    """Deletes messages, but gives up if the bot may not."""
    for message_id in message_ids:
        try:
            await rest.delete_message(channel_id, message_id)
        except errors.ForbiddenError:
            return
```

Better still, ask first what the bot may do. [IDs and permissions](ids-and-permissions.md#what-phobos-has-for-it) shows how.

## What Phobos waits for

When your code stands at `await rest.send_message(...)`, the call waits for two things before it leaves:

1. For a place in its own bucket. Whoever came first goes first.
2. For a place among the 50 calls of the whole bot.

Only this one function waits. Your bot goes on with everything else. As long as the bot runs, no call is dropped because of a limit. But the line is only in memory: if the bot stops, the calls that still wait are gone.

A line can also grow faster than it gets shorter. If your bot writes ten messages a second into one channel, it will be later and later. The way out is to need fewer calls: one message with ten lines and not ten messages, or an edit every few seconds and not after every change. [The cache](../guides/cache.md) can save you many `GET` calls.

## What Phobos tries again

Networks break. For each problem there is one question: can Discord have done the work already?

| What went wrong | Has Discord done it? | What Phobos does |
| --- | --- | --- |
| There was no connection at all. | No. | It tries again. |
| The status is 429. | No. | It waits, and tries again until it works. A [call for a person](../guides/people.md#limits) gives up after ten seconds. |
| The status is 500 or more. | Maybe. | It tries again if that is harmless. |
| The connection broke before the answer was here. | Maybe. | It tries again if that is harmless. |
| The status is anything else from 400 on. | No. | It raises the error at once, because the same call would be wrong again. |

Phobos waits half a second before the second try, then one second, then two. If the fourth try fails too, you get the error. A try also counts as failed when Phobos cannot connect within 10 seconds, or when nothing comes for 30 seconds.

When is it harmless to do something twice? If you delete a message twice, it is as gone as after one time. The same is true for `GET`, `PUT` and `PATCH`. But each `POST` makes something new. If Phobos sent the call for a new channel twice, you could have two channels. So here it raises the error right away. That is [`errors.UnreachableError`][phobos.errors.UnreachableError] if the connection broke, and `errors.ServerError` if the status was 500 or more. In both cases nobody knows if Discord did the work, so look before you try again.

## Why a message is not sent twice

Sending a message is a `POST` too. But nobody wants a bot that loses messages, and nobody wants one that says everything twice. So Discord has a trick for messages, and Phobos uses it.

Phobos makes up a random text for each message, the `nonce`. The word means a number that is used only once. If the answer gets lost, Phobos sends the same message with the same `nonce` again. For some minutes, Discord remembers which ones it has seen from your bot. When it knows this one, it posts nothing, and it returns the message from the first time.

You can watch it. Write `LOSE_THE_FIRST = True` in `look.py` and start it again. Now the little server reads the first call and hangs up without an answer:

```text
POST /channels/2/messages: the connection to Discord failed (ClientConnectionError). Trying again in 0.5 s.
```

The program prints two calls, and both bodies are the same, down to the last letter:

```text
{"allowed_mentions":{"parse":["users"]},"content":"Hello","nonce":"CrgJU2OuITKwwYwMDYfM4g","enforce_nonce":true}
```

Two more kinds of `POST` are safe in this way. Discord takes only one [first answer to an interaction](interactions.md#the-first-answer), and refuses a second one. And opening the direct messages with a person leads to the same channel every time.

Nothing like it exists for a new message through a webhook, or for a new message after the first answer to an interaction. There you get the error right away, as with the new channel, and the message may have arrived.

## Watch the calls of your bot

Make your bot with `bot.Bot(token, logs="DEBUG")`, and the log has a line for each call, with its status and its time:

```text
2026-12-27 01:58:07 DEBUG   phobos.restful   POST /channels/{}/messages has the limit 9d3e1c07.
2026-12-27 01:58:07 DEBUG   phobos.restful   POST /channels/2/messages: 200 after 2 ms
```

The first line comes when Phobos has learned the name of a bucket. The log never holds the token or the text of a message. If you use `restful` without a bot, call `logs.setup("DEBUG")` at the start of your program.

Phobos has a method for every call that a bot can make. If Discord adds a new one tomorrow, you do not have to wait for the next version. [`rest.request`][phobos.restful.RESTClient.request] makes any call, with the same limits:

```python
raw = await rest.request("GET", "/gateway/bot")
print(raw.decode())
```

## What goes wrong

### `403, code 50013. Missing Permissions.`

The bot lacks a right in this channel or this server. In the server settings, give one of its roles what it needs. If it has the right and Discord still refuses, then the role or the person that you want to change [stands above the bot](ids-and-permissions.md#when-the-order-of-the-roles-counts).

### `404, code 10003. Unknown Channel.`

The ID is wrong, or the channel is gone. Many people mix up the ID of the server and the ID of the channel. Check which one you have copied. [IDs and permissions](ids-and-permissions.md#try-it-with-your-own-id) shows where Discord has them.

### `the connection to Discord failed (ClientConnectorError).`

Your computer could not reach Discord, four times in a row. Look at your network. If a browser on the same computer opens Discord, a firewall may stop your program.

### `This is Discord's fault`

The status was 500 or more. Your code is fine. If the call can be repeated without harm, Phobos has tried it four times already. If it makes something new, there was only one try, so look first if Discord has done the work. Then wait a few minutes, and try again.

### `The token is wrong or too old.`

Discord does not know the token. From now on, Phobos makes no more calls, so start the program again with the right one. [Your first bot](../tutorial/first-bot.md#4-get-the-token) shows where to get it.

### ``The client is not open. Use it inside `async with`.``

You use a `restful.RESTClient` of your own, but outside its block. In a bot, use `app.rest`. It is open while the bot runs.

### The log says `too many calls` again and again

One 429 now and then is normal. Many of them mean that somebody else uses the same limit. Look if the bot still runs somewhere else, for example on your old server.

--8<-- "help.md"

## Next

- [Interactions](interactions.md) explains the calls that have only three seconds.
- [IDs and permissions](ids-and-permissions.md) explains the numbers in the path.
- [REST calls](../guides/rest.md) shows all that you can do with the calls.
