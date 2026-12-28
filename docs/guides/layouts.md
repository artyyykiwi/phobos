# Messages and layouts

A message can be one line of text, or a small page with pictures, colors and buttons. This guide shows what a message can hold, how to change it later, and whom it may ping.

## Text is enough

Every call that sends something takes a text:

```python
await context.respond("Hello!")
await channel.send("Hello!")
await message.reply("Hello!")
```

Everything else has a name. An embed can also stand in the place of the text, or you leave the text out:

```python
weather = layouts.Embed("Weather", "Dusty")
await channel.send("**Hello** from Mars!", embeds=[weather])
await channel.send(weather)
```

| You write | It adds |
| --- | --- |
| `embeds=[...]` | [frames with a colored bar](#an-embed) |
| `files=[...]` | [files and pictures](#files-and-pictures) |
| `components=[...]` | [buttons and menus](components.md) |
| `poll=...` | [a poll](#a-poll) |
| `mentions=...` | [whom it pings](#whom-a-message-pings) |
| `silent=True`, `previews=False` | [less noise](#no-sound-and-no-preview) |

Answers, channels, people and [webhooks](webhooks.md) all take the same words. So do the calls that change a message. To build a message in one place and send it in another, make a [`layouts.Message`][phobos.layouts.Message] with these words. It stands in the place of the text, as [below](#change-a-message).

There are two kinds of messages. A classic one has text, embeds, files, a poll and rows of buttons, always in the same order. A [layout](#a-layout) is built of parts, and you choose the order.

### No sound and no preview

```python
await channel.send("Good night.", silent=True)
await channel.send("https://example.com", previews=False)
```

With `silent=True`, the message arrives, but no phone rings. Only a new message can be silent, and not a change. If a command took more than two seconds, it comes too late: "thinking" is a message already.

With `previews=False`, Discord shows no preview of the links. It would hide your own embeds too, so the two do not go together. `await sent.edit("...", previews=True)` shows the previews again, and an edit that brings an embed does so by itself.

## An embed

An embed is a frame with a colored bar at the side. It stands below the text of a message:

```python
report = layouts.Embed(
    "Curiosity",
    "The rover is on its way.",
    url="https://example.com/curiosity",
    color=layouts.Color.GREEN,
    fields=[
        layouts.Field("Speed", "4 cm/s", inline=True),
        layouts.Field("Battery", "80 %", inline=True),
    ],
    thumbnail="https://example.com/rover.png",
    footer="Seen from orbit",
    timestamp=datetime.datetime.now(datetime.UTC),
)
await channel.send(report)
```

You need none of these parts, but an embed without any text or picture is nothing that Discord can show. Two fields with `inline=True` stand next to each other. `thumbnail` is the small picture in the corner, and `image` is the large one below. [`layouts.Embed`][phobos.layouts.Embed] lists everything.

A color is a number. [`layouts.Color`][phobos.layouts.Color] has some with a name. For any other, take the code from a color picker, and write `0x` in the place of the `#`: `color=0xDD88CC`.

## Files and pictures

A picture on the web needs only its address. To send a file of your own, take it from the disk:

```python
file = layouts.File.from_path("map.png", description="A map")
await channel.send("Here.", files=[file])
```

The `description` is read aloud to people who cannot see the picture. With `spoiler=True`, the file stays hidden until someone clicks on it. `layouts.File("map.png", data)` takes any `bytes`, for example a picture that your code has just drawn. A message takes up to 10 files, and [how large they can be](../how-it-works/rest.md#files) depends on the server.

To show your own file inside an embed or a layout, write `attachment://` and its name:

```python
file = layouts.File.from_path("map.png")
embed = layouts.Embed("The map", image="attachment://map.png")
await channel.send(embed, files=[file])
```

## A layout

A layout has no embeds. You stack parts, and buttons can stand in the middle. In the drawing, everything has the name of the function that makes it:

<figure class="diagram">
--8<-- "docs/assets/diagrams/layout-parts.svg"
</figure>

And this is the code for such a message. A text needs no function:

```python
news = layouts.layout(
    "# News from Mars",
    layouts.box(
        layouts.section(
            "**Curiosity** has found water.",
            "It is a little salty.",
            beside=layouts.picture("https://example.com/rover.png"),
        ),
        layouts.separator(),
        layouts.picture("https://example.com/lake.png"),
        color=layouts.Color.GREEN,
    ),
    layouts.row(layouts.link("More", "https://example.com")),
)
await channel.send(news)
```

| Function | What it makes |
| --- | --- |
| [`layouts.layout`][phobos.layouts.layout] | The whole message. It also takes `files=` and `mentions=`. |
| [`layouts.text`][phobos.layouts.text] | Text with Markdown. A line that starts with `#` and a space is a title. |
| [`layouts.box`][phobos.layouts.box] | A frame with a color. A box cannot stand in another box. |
| [`layouts.section`][phobos.layouts.section] | Up to three texts, with one picture or one button beside them. |
| [`layouts.picture`][phobos.layouts.picture] | A picture: small beside a section, and large in a layout or a box. |
| [`layouts.separator`][phobos.layouts.separator] | Space between two parts, with a line or without. |
| [`layouts.row`][phobos.layouts.row] | Up to five buttons, or one menu. |
| [`layouts.link`][phobos.layouts.link] | A button that opens a website. |

With `spoiler=True`, a box or a picture stays hidden until someone clicks on it.

Because these are normal functions, you can build the parts in a loop. This makes one section for each rover, with a button beside it:

```python
class Rover(models.Model, frozen=True, kw_only=True):
    number: int


@app.button("call", "Call home", Rover)
async def call(context: bot.Context, state: Rover) -> None:
    await context.respond(f"Rover {state.number} comes home.")


rovers = ["Curiosity", "Perseverance"]
overview = layouts.layout(
    *(
        layouts.section(name, beside=call.build(Rover(number=number)))
        for number, name in enumerate(rovers)
    )
)
```

`call` is a button that knows its rover. [Buttons, menus and forms](components.md) explains it.

### Which kind should you take?

| | Classic | Layout |
| --- | --- | --- |
| Text | up to 2,000 characters, and more in embeds | up to 4,000 characters in all parts |
| Buttons | always at the end | anywhere |
| Files | shown below the text | shown only where a part names them |
| Polls and stickers | yes | no |
| Can become the other kind | yes | no, never |

The last line matters when you change messages. Discord turns a classic message into a layout, but not back.

Stickers stand in the call and not in a `layouts.Message`: `await channel.send(stickers=[sticker_id])`. It takes up to three from the same server. Webhooks and answers to commands cannot send any.

### Parts without a function

Discord has more parts than these functions. Take them from `models`, and put them between the others. This shows two pictures next to each other, a file to download, and a text that people open with a click:

```python
urls = ["https://example.com/north.png", "https://example.com/south.png"]
more = layouts.layout(
    models.MediaGallery(
        items=tuple(
            models.MediaGalleryItem(media=models.Media(url=url))
            for url in urls
        )
    ),
    models.File(file=models.Media(url="attachment://log.txt")),
    models.Collapsible(
        items=(
            models.CollapsibleItem(
                label="How far is Mars?",
                components=(layouts.text("Very far."),),
            ),
        )
    ),
    files=[layouts.File("log.txt", b"Sol 1: dust")],
)
```

A `models.CollapsibleItem` holds the same parts as a box, but no other `models.Collapsible`. Here a text needs `layouts.text`. `layouts.picture` does not work there, so use a `models.MediaGallery`, as above.

## A poll

```python
poll = layouts.Poll(
    "Where do we land?", ["Jezero", "Gale", "Somewhere flat"], hours=48
)
sent = await channel.send(poll=poll)
```

A poll has up to 10 answers and lasts up to 32 days. With `multiple=True`, people can pick several. Nobody can change a poll after it was sent, but `await sent.end_poll()` ends it early.

## Names, times and Markdown

In a text, Discord reads the same signs as when you write yourself: `**bold**`, `*slanted*`, `||hidden||`, and `- ` in front of each line of a list. This is called Markdown.

People, channels, roles and the emojis of a server write themselves into a text. Discord shows a name to click on:

```python
await context.respond(f"{context.user}, go to {channel} and ask for {role}.")
```

A person in the text gets a ping. For the name alone, write `context.user.display_name`.

The part [`markdown`](../reference/markdown.md) does what is easy to get wrong by hand:

| You write | People see |
| --- | --- |
| `markdown.time(start, "relative")` | "in 2 hours". It changes by itself |
| `markdown.time(start)` | the date and the time, in their own language and time zone |
| `markdown.escape(name)` | the text as it is, also with a `*` or a `_` in it |
| `markdown.link("Website", url)` | a word that leads to a page. With `preview=False`, this link has no preview |
| `markdown.code_block(text, "python")` | code in a frame, whatever signs are in it |

```python
name = markdown.escape(context.user.display_name)
start = datetime.timedelta(hours=2)
await channel.send(f"{name} starts {markdown.time(start, 'relative')}.")
```

`start` is a time with a time zone, or how long it is from now. Use `markdown.escape` for every name and text that comes from people. Otherwise, a name such as `_ada_` looks wrong, and somebody can hide a link behind other words. It does not decide who gets a ping. The next part does.

A message has space for 2,000 characters. `markdown.split` cuts a longer text into pieces, at the end of a line if it can:

```python
story = "Once upon a time, there was a rover.\n" * 100
for part in markdown.split(story):
    await channel.send(part)
```

For a very long text, a file is kinder than twenty messages.

## Whom a message pings

A bot often repeats what somebody has written. What if that is `@everyone`? With Phobos, nothing happens. A message pings only the people in its text, but no roles and not `@everyone`. The text still looks the same.

If you do want to ping a role, say which one:

```python
await channel.send(
    f"{role} There is news!", mentions=layouts.Mentions(roles=[role.id])
)
```

[`layouts.Mentions`][phobos.layouts.Mentions] has two more: `everyone=True` for `@everyone` and `@here`, and `users=False` for a message that pings nobody. With `users=[...]`, only these IDs get a ping. For `@everyone` and most roles, the bot also needs the permission to mention everyone. In code, it is `MENTION_EVERYONE`.

A `reply` does not ping the person it answers.

## Change a message

```python
sent = await channel.send("Loading ...")
await sent.edit("Done.")
```

After a click on a button, `context.update` does the same with its message. What `context.respond` returns has an [`edit`](commands.md#change-an-answer-or-take-it-back) too.

A changed message looks exactly like the new one. Everything that you leave out goes away: embeds, buttons and files too. So build the whole message again and not only the new part. A function that returns a `layouts.Message` is good for this:

```python
def build_score(points: int) -> layouts.Message:
    """Builds the whole message for a score."""
    score = layouts.Embed("Score", str(points))
    rules = layouts.link("Rules", "https://example.com/rules")
    return layouts.Message(embeds=[score], components=[rules])


sent = await channel.send(build_score(0))
await sent.edit(build_score(1))
```

## Phobos counts for you

Discord has a limit for almost every part of a message. Phobos knows most of them. It checks them before it sends anything, and names all problems at once. These are the ones that people meet first:

| What | Limit |
| --- | --- |
| Text of a classic message | 2,000 characters |
| Embeds | 10, with 6,000 characters together |
| Title and description of an embed | 256 and 4,096 characters |
| Fields of an embed | 25 |
| Name and value of a field | 256 and 1,024 characters |
| Parts of a layout, also those inside of others | 40 |
| Text on a button | 80 characters |

You can ask for the same check yourself, for example in a test. [`layouts.check`][phobos.layouts.check] sends nothing. It raises an error if something does not fit:

```python
def test_the_score_fits() -> None:
    layouts.check(build_score(1_000_000))
```

## What goes wrong

### `There is no argument 'embed' here. Did you mean embeds?`

All these words are plural, also for one thing: `embeds=[card]`, `files=[file]`.

### `content: 2001 characters, the limit is 2000`

The whole error starts with `Discord would refuse this message.` Nothing was sent. Make the text shorter, [split it](#names-times-and-markdown), send it as a file, or show it in [pages that people can turn](components.md#pages-to-turn).

### `it is empty, so give it some content`

The text is empty or has only spaces. This often happens when the text comes from a variable. Print it first.

### `a layout cannot hold embeds too, so use layouts.text, layouts.box and layouts.row for them`

A message is classic or a layout, but never both. Put everything into the layout. `layouts.box cannot stand in components, only in layouts.layout` means the same: there is a box beside a normal text.

### `Extra positional arguments provided`

A name is missing. Write `layouts.Message("Hello", embeds=[report])`. Only the first values can stand without one: the text of a message, and the title and the description of an embed.

### `this Embed came from Discord, and nobody can send it again as it is`

The embeds in `message.embeds` are only for reading. Build a `layouts.Embed` with the parts that you need.

### `400, code 50035. Invalid Form Body`

Here, Phobos saw no problem, but Discord did. The text behind it names the part. Often it is one of these:

- You tried to change a layout into a classic message. Send a new message, or build the change as a layout too.
- An embed is empty, or one of its fields has an empty name or value.
- The address of a picture in a layout does not start with `https://` or `attachment://`. In an embed, Phobos finds that itself.

### The picture does not show

Is the name behind `attachment://` exactly the name of the file? A path such as `images/map.png` does not work. For an embed, Phobos looks at the name before it sends anything. In a layout, a file also needs a part that names it.

### The role gets no ping

Phobos stops it, unless `mentions=layouts.Mentions(roles=[...])` names the role. If it still does not work, the bot has no permission for it.

--8<-- "help.md"

## Next

- [Buttons, menus and forms](components.md): what happens after a click
- [Models](models.md): what you can do with a message after it was sent
- [REST calls](rest.md): how a message gets to Discord
