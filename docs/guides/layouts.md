# Messages and layouts

A message can be one line of text, or a small page with pictures, colors and buttons. This guide shows what a message can hold, how to change it later, and whom it may ping.

## Text is enough

Every call that sends something takes a text:

```python
await context.respond("Hello!")
await channel.send("Hello!")
await message.reply("Hello!")
```

For more than text, build a [`layouts.Message`][phobos.layouts.Message]. All of these calls take it in the place of the text:

```python
hello = layouts.Message(
    content="**Hello** from Mars!",
    embeds=[layouts.Embed(title="Weather", description="Dusty")],
)
await context.respond(hello)
```

The names in front of the values are needed: `content="Hello"`, not only `"Hello"`. A message has so many parts that nobody would know the right order.

There are two kinds of messages. A classic one has text, embeds, files, a poll and rows of buttons, always in the same order. A [layout](#a-layout) is built of parts, and you choose the order.

## An embed

An embed is a frame with a colored bar at the side. It stands below the text of a message:

```python
report = layouts.Embed(
    title="Curiosity",
    url="https://example.com/curiosity",
    description="The rover is on its way.",
    color=0xDD88CC,
    fields=[
        layouts.Field(name="Speed", value="4 cm/s", inline=True),
        layouts.Field(name="Battery", value="80 %", inline=True),
    ],
    thumbnail="https://example.com/rover.png",
    footer=layouts.Footer(text="Seen from orbit"),
    timestamp=datetime.datetime.now(datetime.UTC),
)
await channel.send(layouts.Message(embeds=[report]))
```

You need none of these parts, but an embed without any text or picture is nothing that Discord can show. Two fields with `inline=True` stand next to each other. `thumbnail` is the small picture in the corner, and `image` is the large one below. [`layouts.Embed`][phobos.layouts.Embed] lists everything.

A color is a number. Take the code from any color picker, and write `0x` in the place of the `#`.

## Files and pictures

A picture on the web needs only its address. To send a file of your own, read it and give it a name:

```python
data = pathlib.Path("map.png").read_bytes()
file = layouts.File(name="map.png", data=data, description="A map")
await channel.send(layouts.Message(content="Here.", files=[file]))
```

The `description` is read aloud to people who cannot see the picture. A message takes up to 10 files. [How large they can be](../how-it-works/rest.md#files) depends on the server.

A file does not have to exist on your disk. `data` takes any `bytes`, for example a picture that your code has just drawn.

To show your own file inside an embed or a layout, write `attachment://` and its name:

```python
file = layouts.File(name="map.png", data=data)
embed = layouts.Embed(title="The map", image="attachment://map.png")
await channel.send(layouts.Message(embeds=[embed], files=[file]))
```

## A layout

A layout has no text and no embeds. You stack parts, and buttons can stand in the middle. In the drawing, everything has the name of the function that makes it:

<figure class="diagram">
--8<-- "docs/assets/diagrams/layout-parts.svg"
</figure>

And this is the code for such a message:

```python
website = models.Button(
    label="More",
    url="https://example.com",
    style=models.ButtonStyle.LINK,
)

base = layouts.layout(
    layouts.text("# News from Mars"),
    layouts.box(
        layouts.section(
            "**Curiosity** has found water.",
            "It is a little salty.",
            beside=layouts.picture("https://example.com/rover.png"),
        ),
        layouts.separator(),
        layouts.picture("https://example.com/lake.png"),
        color=0x55DD99,
    ),
    layouts.row(website),
)
await channel.send(base)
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

With `spoiler=True`, a box or a picture stays hidden until someone clicks on it.

Because these are normal functions, you can build the parts in a loop. This makes one section for each rover, with a button beside it:

```python
class Rover(models.Model, frozen=True, kw_only=True):
    number: int


@app.button("call", "Call home", Rover)
async def call(context: interactions.Context, state: Rover) -> None:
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

Stickers do not stand in the `layouts.Message` but in the call: `await channel.send("", stickers=[sticker_id])`. It takes up to three from the same server. Webhooks and answers to commands cannot send any.

### Parts without a function

Discord has more parts than the seven functions. Take them from `models`, and put them between the others. This shows two pictures next to each other, a file to download, and a text that people open with a click:

```python
def show(url: str) -> models.MediaGalleryItem:
    """Makes one picture of a gallery."""
    return models.MediaGalleryItem(media=models.Media(url=url))


more = layouts.layout(
    models.MediaGallery(
        items=(
            show("https://example.com/north.png"),
            show("https://example.com/south.png"),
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
    files=[layouts.File(name="log.txt", data=b"Sol 1: dust")],
)
```

A `models.CollapsibleItem` holds the same parts as a box, but no other `models.Collapsible`. `layouts.picture` does not work there either, so use a `models.MediaGallery`, as above.

## A poll

```python
poll = layouts.Poll(
    question="Where do we land?",
    answers=["Jezero", "Gale", "Somewhere flat"],
    hours=48,
)
sent = await channel.send(layouts.Message(poll=poll))
```

A poll has up to 10 answers and lasts up to 32 days. With `multiple=True`, people can pick several. Nobody can change a poll after it was sent, but `await sent.end_poll()` ends it early.

## Names, times and Markdown

In a text, Discord reads the same signs as when you write yourself: `**bold**`, `*slanted*`, `||hidden||`, and `- ` in front of each line of a list. This is called Markdown. If you want to see the sign itself, put a `\` in front of it.

People, channels and roles have a text that Discord shows as a name to click on. It is called `mention`, and an emoji of a server has one too:

```python
await context.respond(
    f"{context.user.mention}, go to {channel.mention} and ask for "
    f"{role.mention}."
)
```

For a time, write the seconds since 1970 between `<t:` and `>`. Everybody then sees it in their own time zone and language. With `:R` at the end, it reads like "in 2 hours". `:t` shows only the time, and `:D` only the date:

```python
start = datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=2)
seconds = int(start.timestamp())
await channel.send(f"We start <t:{seconds}:R>, at <t:{seconds}:t>.")
```

## Whom a message pings

A bot often repeats what somebody has written. What if that is `@everyone`? With Phobos, nothing happens. A message pings only the people in its text, but no roles and not `@everyone`. The text still looks the same.

If you do want to ping a role, say which one:

```python
news = layouts.Message(
    content=f"{role.mention} There is news!",
    mentions=layouts.Mentions(roles=[role.id]),
)
await channel.send(news)
```

[`layouts.Mentions`][phobos.layouts.Mentions] has two more: `everyone=True` for `@everyone` and `@here`, and `users=False` for a message that pings nobody. With `users=[...]`, only these IDs get a ping. For `@everyone` and most roles, the bot also needs the permission to mention everyone. In code, it is `MENTION_EVERYONE`.

A `reply` does not ping the person it answers.

## Change a message

```python
sent = await channel.send("Loading ...")
await sent.edit("Done.")
```

After a click on a button, `context.update` does the same with its message.

A changed message looks exactly like the new one. Everything that you leave out goes away: embeds, buttons and files too. So build the whole message again and not only the new part. A function that returns a `layouts.Message` is good for this:

```python
def build_score(points: int) -> layouts.Message:
    """Builds the whole message for a score."""
    embed = layouts.Embed(title="Score", description=str(points))
    return layouts.Message(embeds=[embed])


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

### `content: 2001 characters, the limit is 2000`

The whole error starts with `Discord would refuse this message.` Nothing was sent. Make the text shorter, send it as a file, or show it in [pages that people can turn](components.md#pages-to-turn).

### `it is empty, so give it some content`

The text is empty or has only spaces. This often happens when the text comes from a variable. Print it first.

### `a layout cannot hold content too, so use layouts.text, layouts.box and layouts.row for them`

A message is classic or a layout, but never both. Put the text into `layouts.text`.

### `TypeError: Extra positional arguments provided`

A name is missing. Write `layouts.Message(content="Hello")` and `layouts.Embed(title="Hello")`.

### `AttributeError: 'int' object has no attribute 'strip'`

A part of your message is a number, but it has to be a text. Write `value=str(points)`.

### `embed timestamp: it has no time zone`

Write `datetime.datetime.now(datetime.UTC)` and not `datetime.datetime.now()`.

### `a button cannot stand in layouts.layout, only in layouts.row or layouts.section(beside=...)`

Every part has its places. The error names the right ones.

### `layouts.layout cannot hold str. Use parts such as layouts.text(...)`

A text alone is no part. Write `layouts.text("Hello")`. A list is no part either, so write `layouts.row(yes, no)` and not `layouts.row([yes, no])`. If you already have a list, put a `*` in front of it: `layouts.layout(*parts)`.

### `400, code 50035. Invalid Form Body`

Here, Phobos saw no problem, but Discord did. The text behind it names the part. Often it is one of these:

- You tried to change a layout into a classic message. Send a new message, or build the change as a layout too.
- An embed is empty, or one of its fields has an empty name or value.
- The address of a picture does not start with `https://` or `attachment://`.

### The picture does not show

Is the name behind `attachment://` exactly the name of the file? A path such as `images/map.png` does not work. In a layout, a file also needs a part that names it.

### The role gets no ping

Phobos stops it, unless `mentions=layouts.Mentions(roles=[...])` names the role. If it still does not work, the bot has no permission for it.

--8<-- "help.md"

## Next

- [Buttons, menus and forms](components.md): what happens after a click
- [Models](models.md): what you can do with a message after it was sent
- [REST calls](rest.md): how a message gets to Discord
