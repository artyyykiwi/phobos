# Webhooks

A webhook is an address that belongs to one channel. Whatever a program sends to it appears there as a message. The program needs no bot, no token and no gateway. This is the easiest way to get news into Discord: a finished backup, a new version, a form from your website.

A webhook can only post. It does not hear what people write, takes no commands and gives no roles. If your program should answer people, it needs a bot. [Your first bot](../tutorial/first-bot.md) is quickly made.

## Get the address

1. In Discord, open the settings of the channel, and go to **Integrations**, then **Webhooks**.
2. Make a new webhook and give it a name.
3. Copy its URL.

You need the permission to manage webhooks in this channel.

!!! danger "The URL is a password"

    Whoever has the URL can post in your channel, and even delete the webhook. Keep it out of your code, and out of GitHub. If somebody has seen it, delete the webhook and make a new one.

Give the URL to your terminal, as you do with the token of a bot:

=== "Linux and macOS"

    ```bash
    read -rs WEBHOOK_URL && export WEBHOOK_URL
    ```

=== "Windows"

    ```powershell
    $env:WEBHOOK_URL = Read-Host "URL"
    ```

## Post a message

```python title="news.py"
import asyncio
import os

from phobos import restful


async def main() -> None:
    """Posts one message."""
    url = os.environ["WEBHOOK_URL"]
    async with restful.WebhookClient(url, name="Backup") as webhook:
        await webhook.send("The backup is done.")


asyncio.run(main())
```

That is the whole program. [`restful.WebhookClient`][phobos.restful.WebhookClient] needs only the URL. `name=` is the name that stands above the messages. Without it, Discord shows the name of the webhook.

`send` takes the same messages as a bot does, with embeds, files, layouts and polls:

```python
async def report(webhook: restful.WebhookClient, log: bytes) -> None:
    """Posts the end of a backup, with its log."""
    card = layouts.Embed("Backup", color=layouts.Color.GREEN)
    file = layouts.File("backup.log", log)
    await webhook.send(embeds=[card], files=[file])
```

[Messages and layouts](layouts.md) shows everything that you can build. One thing is different: the buttons. A click is an event for an app. A webhook that a person made in the settings has no app behind it, so only buttons with a link work there. Discord allows other buttons only in webhooks that belong to an app: those that [your bot has made](#a-webhook-from-your-bot), and those that [somebody gives you with a login](people.md#a-webhook-that-somebody-gives-you).

The pings are as careful as everywhere in Phobos: people in the text get one, but roles and `@everyone` do not. This matters even more here. A webhook that a person made has no role in the server, so no permission stops its pings.

## Threads and forums

`thread_id=` posts into a thread of the channel. In a forum there are only threads, so there you name one, or you start a new post with a title:

```python
async def announce(webhook: restful.WebhookClient) -> None:
    """Starts a post in a forum, and answers in it."""
    post = await webhook.send("It is out!", thread_name="Version 2")
    await webhook.send("Questions?", thread_id=post.channel_id)
```

Some forums want a label on each post. `applied_tags=` takes the IDs of up to five.

If all messages go into the same thread, write it once at the end of the URL: `?thread_id=` and the ID.

## Change it later

`send` gives you the message. With its ID, the webhook can change and delete it. It can do that only with its own messages:

```python
async def build(webhook: restful.WebhookClient) -> None:
    """Says how the work goes, always in the same message."""
    message = await webhook.send("Building ...")
    await asyncio.sleep(5)
    await webhook.edit_message(message.id, "Done.")
```

For a message in a thread, these calls need the `thread_id=` too. Will your program end in the meantime? Then save `message.id` somewhere, because it needs the ID again next time.

The methods of the message itself, such as `message.delete()`, do not work here. They belong to a bot.

There are four more methods. `get_message` reads one of its own messages, `get_webhook` says what Discord knows about the webhook, `modify_webhook` changes its name and picture for everyone, and `delete_webhook` ends it.

## A webhook from your bot

A bot with the permission Manage Webhooks can make webhooks too. With one, it can write each message under another name and with another picture:

```python
hook = await channel.create_webhook(name="Bridge")
async with restful.WebhookClient(hook) as webhook:
    await webhook.send(
        "Hello from the other side!",
        name=user.display_name,
        avatar_url=user.avatar_url,
    )
```

Discord refuses some names, such as those with "Discord" in them.

!!! warning "Say who really speaks"

    People trust a name and a picture. Write in someone's name only what they have written themselves, and only if they know about it.

A channel can have only 15 webhooks. So look first if your own one is still there. `hook.delete()` removes one:

```python
found = await channel.fetch_webhooks()
hook = models.find(found, name="Bridge", user=app.me)
if hook is None:
    hook = await channel.create_webhook(name="Bridge")
```

`user=app.me` finds only those that your bot has made itself. Should another program post into the channel? Then make a webhook [in the settings](#get-the-address), and give it that address and not the token of your bot.

## The other direction

Discord uses the same word for something else. With webhook *events*, Discord calls your web server when something happens, for example when somebody adds your app. That is part of [Commands over HTTP](http-endpoint.md#events-over-http).

## What goes wrong

### `This is not a webhook URL. It looks like https://discord.com/api/webhooks/<number>/<token>.`

The URL is not complete, or it is the address of a channel. Copy it again from the settings.

### `This webhook came without its token.`

Discord does not show your bot the token of every webhook. Make [one of your own](#a-webhook-from-your-bot).

### `404, code 10015. Unknown Webhook`

Somebody has deleted the webhook. The client then stops, and every later call raises the same [`errors.NotFoundError`][phobos.errors.NotFoundError] without asking Discord. It would block a program that keeps trying.

### `the connection to Discord failed`

If you got this error while sending, the message may have arrived. Phobos does not send it a second time, because [Discord has no protection against doubles](../how-it-works/rest.md#why-a-message-is-not-sent-twice) for webhooks. Decide which is worse for you, no message or two of them.

### `This Message has no client, so Message.delete() cannot work.`

Use `webhook.delete_message(message.id)`.

### The button is missing

The webhook was made by a person, and the button is not a link. See [above](#post-a-message).

--8<-- "help.md"

## Next

- [Messages and layouts](layouts.md): embeds, pictures and pings
- [REST calls](rest.md): more than one channel, with the token of a bot
- [Security](security.md): where to keep a secret
