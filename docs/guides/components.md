# Buttons, menus and forms

A message can carry buttons and menus, and a click can open a form that asks for more. This guide shows how to make each of them, who may use them, how they remember what they are about, and what to do when one stays silent. Discord's word for a part of a message is component, so in Phobos all of this is in `components`.

Have you never made a button? [The tutorial](../tutorial/buttons-and-forms.md) builds a small example step by step.

## A button

This bot answers `/greet` with a button. Whoever clicks it gets a hello:

=== "Function"

    ```python title="bot.py"
    from phobos import bot

    app = bot.Bot()


    @app.button("hello", "Say hello")
    async def hello(context: bot.Context) -> None:
        await context.respond(f"Hello {context.user}!")


    @app.command()
    async def greet(context: bot.Context) -> None:
        """Get a button."""
        await context.respond("Click it.", components=[hello.build()])


    app.run()
    ```

=== "Class"

    ```python title="bot.py"
    from typing import override

    from phobos import bot
    from phobos import commands
    from phobos import components

    app = bot.Bot()


    class Hello(components.Button[components.Empty]):
        name = "hello"
        label = "Say hello"

        @override
        async def click(
            self, context: bot.Context, state: components.Empty
        ) -> None:
            await context.respond(f"Hello {context.user}!")


    class Greet(commands.Command):
        name = "greet"
        description = "Get a button"

        @override
        async def run(self, context: bot.Context) -> None:
            await context.respond("Click it.", components=[Hello.build()])


    app.add_component(Hello())
    app.add(Greet())

    app.run()
    ```

There are two steps:

1. **Say what a click does.** The button has a name and a label. The name is `"hello"`. Nobody sees it, but Discord sends it back with every click, and so Phobos finds your code. The label is the text on the button. In a class, `components.Empty` says that the button [carries no data](#a-button-that-remembers).
2. **Put one into a message.** `hello.build()` makes the button, and `components` takes a list of them.

A name has 1 to 32 English letters, digits, `-` or `_`. Choose one that you will not change, because the buttons on old messages look for it, even after years. Buttons, menus and forms share one list of names, so each needs its own.

Phobos puts up to five buttons next to each other, and then begins a new row. A message takes up to five rows. To choose the rows yourself, write `components=[layouts.row(one, two), layouts.row(three)]`.

[`Bot.button`][phobos.bot.Bot.button] has a `style` and an `emoji` too. `models.ButtonStyle.PRIMARY` stands out, `SUCCESS` is for a yes, and `DANGER` is for what nobody can undo. Without one, a button is `SECONDARY`, which is grey. For an emoji that your server or your app uploaded, write `emoji="<:name:id>"`.

A button that opens a website needs no code. The bot does not hear of its clicks:

```python
website = layouts.link("Website", "https://example.com")
await context.respond("Read more:", components=[website])
```

One button can look different from the others. Say it when you build it. With `disabled=True`, it is grey, and nobody can click it:

```python
button = hello.build(label="Say hello again", disabled=True)
```

## Who may click

**Everybody who sees a button can click it**, also when the message answers somebody else. If it is for one person, give them to `build`:

```python
@app.button("yes", "Delete", style=models.ButtonStyle.DANGER)
async def yes(context: bot.Context) -> None:
    await context.update("It is gone.")


@app.button("no", "Keep it")
async def no(context: bot.Context) -> None:
    await context.delete()


@app.command()
async def forget(context: bot.Context) -> None:
    """Delete everything that I know about you."""
    await context.respond(
        "Sure?",
        components=[
            yes.build(only_for=context.user),
            no.build(only_for=context.user),
        ],
    )
```

`only_for` takes a user, a member or an ID. Whoever else clicks reads "This is not for you.", nobody else sees that, and your code does not run. Menus have it too.

For a button that only moderators may use, write `needs`, as for a command. Phobos looks at each click:

```python
@app.button(
    "approve", "Approve", needs=permissions.Permissions.MANAGE_MESSAGES
)
async def approve(context: bot.Context) -> None:
    await context.update(f"{context.user} has approved this.")
```

Discord does not hide such a button, so everybody still sees it. Menus and forms take `needs` as well, and all of them take `checks`. [Permissions and checks](permissions-and-checks.md) has more.

## Three ways to answer a click

In a command, there is one way to answer. After a click, there are three. The frames show what the person sees:

<figure class="diagram">
--8<-- "docs/assets/diagrams/click-answers.svg"
</figure>

- `context.respond("...")` sends a new message. With `private=True`, only the person who clicked reads it.
- `context.update("...")` changes the message with the button. The message then looks exactly like the new one. So a button that you do not name goes away.
- `context.open_form(...)` opens [a form](#a-form).

`context.delete()` removes the message with the button. You can also do nothing. Then the message stays as it is, and nobody sees an error.

`update` is the easy way to a button that works only once:

```python
@app.button("claim", "I do it")
async def claim(context: bot.Context) -> None:
    await context.update(f"{context.user} takes care of it.")
```

To keep the button, name it again: `context.update("...", components=[claim.build()])`. If it should stay but turn grey, build it with `disabled=True`, as above.

Two people can click at the same moment. Then your function runs twice. If only one of them may win, let your database decide who was first.

## A button that remembers

The function of a button runs for every message that has one. How does it know which order to pay, or whose game this is? Put the answer into the button. It is called the state, and it is a small class of your own:

```python
class Order(models.Model, frozen=True, kw_only=True):
    coins: int


@app.button("pay", "Pay", Order)
async def pay(context: bot.Context, state: Order) -> None:
    await context.update(f"You paid {state.coins} coins.")


@app.command()
async def buy(context: bot.Context, coins: int) -> None:
    """Buy some coins."""
    button = pay.build(Order(coins=coins), only_for=context.user)
    await context.respond("Ready?", components=[button])
```

`Order` is the third argument of the decorator, and `build` gets an order. After the click, `state` is that order again. A class says it twice: `components.Button[Order]`, and `state_type = Order` below it.

The state travels in the message itself and not in the memory of your bot. So the button works after a restart, and next year too. [How that looks in bytes](../how-it-works/interactions.md#a-place-for-data-in-every-button) is another page. For your code, four rules follow:

- **Only small and simple things fit.** Use IDs, numbers, text, times, enums and tuples of them. There is space for about 7 IDs or 60 letters, and `only_for` takes the space of 8 letters. For more, store it yourself and put only its number into the state.
- **It is no place for a secret.** The state is written in another form, but it is not encrypted.
- **A new field needs a default.** Then the old buttons still work. If you rename or remove a field, their buttons stop, and the person reads "This button is out of date."
- **There is no timeout.** A button works until you remove it, or until its function says no.

For a button that ends, put the time into the state:

```python
class Raffle(models.Model, frozen=True, kw_only=True):
    ends_at: datetime.datetime


@app.button("join", "Join", Raffle)
async def join(context: bot.Context, state: Raffle) -> None:
    if datetime.datetime.now(datetime.UTC) > state.ends_at:
        await context.update("This raffle is over.")
        return
    await context.respond("Good luck!", private=True)
```

## A menu

A menu lets people pick from a list:

=== "Function"

    ```python
    @app.menu(
        "color",
        "Pick a color",
        choices={"Red": "FF0000", "Green": "00FF00"},
    )
    async def pick_color(context: bot.Context, picked: list[str]) -> None:
        await context.update(f"The code of your color is {picked[0]}.")


    @app.command()
    async def color(context: bot.Context) -> None:
        """Pick a color."""
        await context.respond("Which one?", components=[pick_color.build()])
    ```

    The second text is the placeholder. People read it before they pick.

=== "Class"

    ```python
    class Color(components.Menu[components.Empty]):
        name = "color"
        placeholder = "Pick a color"
        choices = {"Red": "FF0000", "Green": "00FF00"}

        @override
        async def pick(
            self,
            context: bot.Context,
            state: components.Empty,
            values: list[str],
        ) -> None:
            await context.update(f"The code of your color is {values[0]}.")


    app.add_component(Color())
    ```

    `Color.build()` makes a menu for a message.

You always get a list, also if people can pick only one thing.

People read "Red", and your code gets `"FF0000"`. If both are the same, a list is enough: `choices=["Red", "Green"]`. There can be up to 25. A menu stands alone in its row.

Are the choices different each time? Leave them out of the menu, and give them to `build`:

```python
@app.menu("song", "Pick up to three", max_values=3)
async def pick_song(context: bot.Context, picked: list[str]) -> None:
    await context.update(f"Next: {', '.join(picked)}")


menu = pick_song.build(choices=["Moonlight", "Orbit"])
```

`max_values` lets people pick several at once, and `min_values` says how many they must pick at least. If `build` gets fewer choices than that, it raises an error. With `min_values=0`, the list can be empty.

Each line can also have a small text below it, or an emoji. For that, put [`models.SelectOption`][phobos.models.SelectOption] objects into the list, such as `models.SelectOption(label="Orbit", value="orbit", description="4 minutes")`.

### People, roles and channels

Discord can also fill a menu by itself. The type of the list says with what:

```python
@app.menu("winner", "Who wins?")
async def pick_winner(context: bot.Context, picked: list[models.User]) -> None:
    await context.update(f"{picked[0]} wins!")
```

A class has the setting `kind` for this, and finds the objects in `self`:

| What people pick | In a function | `kind` in a class | Where a class finds it |
| --- | --- | --- | --- |
| your own `choices` | `list[str]` | `MenuKind.TEXT` | `values` |
| people | `list[models.User]` | `MenuKind.USER` | `self.users` |
| roles | `list[models.Role]` | `MenuKind.ROLE` | `self.roles` |
| channels | `list[models.Channel]` | `MenuKind.CHANNEL` | `self.channels` |
| people and roles | only a class can do this | `MenuKind.MENTIONABLE` | `self.users` and `self.roles` |

For channels, `channel_types=[models.ChannelType.GUILD_TEXT]` offers only the text channels.

A menu can have a state, just as a button does. Its class is the third argument, and the function gets the state before the list:

```python
class Song(models.Model, frozen=True, kw_only=True):
    number: int


@app.menu("rate", "How was it?", Song, choices=["Good", "Bad"])
async def rate(context: bot.Context, state: Song, picked: list[str]) -> None:
    await context.update(f"Song {state.number}: {picked[0]}")
```

## A form

A form opens in front of the person and asks up to five questions. Discord calls it a modal. It opens after a command or after a click:

=== "Function"

    ```python
    @app.form(
        "report",
        "Report a problem",
        fields={
            "text": components.TextField("What happened?", long=True),
            "urgent": components.CheckField("It is urgent"),
        },
    )
    async def report(context: bot.Context, text: str, urgent: bool) -> None:
        print("Urgent:" if urgent else "Later:", text)
        await context.respond("Thank you.", private=True)


    @app.command()
    async def problem(context: bot.Context) -> None:
        """Tell us what does not work."""
        await context.open_form(report.build())
    ```

    Each field has a name. The answer comes in the parameter with the same name.

=== "Class"

    ```python
    class Report(components.Form[components.Empty]):
        name = "report"
        title = "Report a problem"
        text = components.TextField("What happened?", long=True)
        urgent = components.CheckField("It is urgent")

        @override
        async def submit(
            self, context: bot.Context, state: components.Empty
        ) -> None:
            print("Urgent:" if self.urgent else "Later:", self.text)
            await context.respond("Thank you.", private=True)


    app.add_component(Report())
    ```

    In the class, `text` is the question. In `submit`, `self.text` is the answer. `Report.build()` makes a form for `context.open_form`.

There are four kinds of fields:

| Field | What the person sees | What you get |
| --- | --- | --- |
| [`TextField`][phobos.components.TextField] | a line for text, or a big box with `long=True` | `str` |
| [`ChoiceField`][phobos.components.ChoiceField] | a list with `choices` | `str` |
| [`CheckField`][phobos.components.CheckField] | a box for yes or no | `bool` |
| [`FileField`][phobos.components.FileField] | a place for files | all files |

A field must have an answer, unless you write `required=False`. Then you get an empty text or no files. Only a `CheckField` never needs one. The reference has more settings for each field, such as `max_length` and `placeholder` for a text.

A `FileField` takes one file, or up to ten with `max_files`. You get a [`models.Attachment`][phobos.models.Attachment] for each. The type of the parameter is `list[models.Attachment]`, also for one file. [Take a file](commands.md#take-a-file) shows how to read what is inside.

Phobos checks the answers again when they arrive, because somebody can use a changed app. For a rule of your own, raise [`errors.BadValueError`][phobos.errors.BadValueError]. The person reads its text:

```python
@app.form(
    "age",
    "Your age",
    fields={"age": components.TextField("How old are you?")},
)
async def ask_age(context: bot.Context, age: str) -> None:
    if not age.isdecimal():
        raise errors.BadValueError("Write your age as a number.")
    await context.respond(f"You are {int(age)} years old.", private=True)
```

The form is closed by then, so the person has to open it again.

A form must be the first answer, and it has to open within two seconds. So do slow work, such as reading from your database, when the person sends the form.

### A form with something in it

A form usually opens empty. With `filled`, it opens with the old values, so people can change them. The names are those of the fields. This note has a button that edits it:

```python
@app.form(
    "note",
    "Your note",
    fields={"text": components.TextField("Text", long=True, max_length=2000)},
)
async def note(context: bot.Context, text: str) -> None:
    button = edit.build(only_for=context.user)
    await context.update(text, components=[button])


@app.button("edit", "Edit")
async def edit(context: bot.Context) -> None:
    old = context.message.content if context.message else ""
    await context.open_form(note.build(filled={"text": old}))
```

If a form came from a button, `context.update` in the form changes the message with that button. So here, the new text replaces the old one.

A `TextField` takes a text, a `ChoiceField` one of its choices as you get it, and a `CheckField` takes `True` or `False`. A `FileField` always opens empty. The person who opens the form can read what is in it. So if that is private, build the button that opens it with `only_for`.

A form can have a state too, just as a button does.

## Pages to turn

For long lists, [`components.Pages`][phobos.components.Pages] gives you the buttons "Back" and "Next". You say how many pages there are, and what one of them shows. Pages start at 0:

```python
RULES = ["Be kind.", "No spam.", "Have fun."]


class Rules(components.Pages):
    name = "rules"

    @override
    async def count(self) -> int:
        return len(RULES)

    @override
    async def show(self, number: int) -> str:
        return f"Rule {number + 1}: {RULES[number]}"


app.add_component(Rules())


@app.command()
async def rules(context: bot.Context) -> None:
    """Read the rules."""
    await Rules().open(context)
```

Only the person who opened the pages can turn them. `for_everyone = True` changes that. A page can also be a [`layouts.Embed`](layouts.md#an-embed) or a whole `layouts.Message`.

The two buttons know only the number of the page, and who opened it. So `Pages` forgets what you give to the object: after `Search("cat").open(context)`, the word is gone at the first click. For pages about something, take [`components.StatefulPages`][phobos.components.StatefulPages]. They carry a state, and give it to `count` and `show`:

```python
SONGS = ["Moonlight", "Moon River", "Orbit"]


class Search(models.Model, frozen=True, kw_only=True):
    word: str


class Results(components.StatefulPages[Search]):
    name = "results"
    state_type = Search

    @override
    async def count(self, state: Search) -> int:
        return len(find_songs(state.word))

    @override
    async def show(self, state: Search, number: int) -> str:
        return find_songs(state.word)[number]


def find_songs(word: str) -> list[str]:
    return [song for song in SONGS if word in song]


app.add_component(Results())


@app.command()
async def find(
    context: bot.Context,
    word: Annotated[str, commands.string("A part of it", max_length=20)],
) -> None:
    """Find a song."""
    await Results().open(context, Search(word=word))
```

There is less space than in a button of your own: about 45 letters, if the name is short. If the state does not fit, `open` raises an error, and nothing is sent. So set a limit for what people can write, such as the `max_length` here.

## Many actions behind one button

An overflow menu is a small button with a list of actions behind it. It stands in a [layout](layouts.md#a-layout). Each line has the `custom_id` of a button, and a click on it runs that button:

```python
delete = models.MenuActionItem(
    label="Delete",
    custom_id=yes.build(only_for=context.user).custom_id,
    style=models.MenuActionItemStyle.DANGER,
)
actions = models.OverflowMenu(
    groups=(models.OverflowMenuGroup(components=(delete,)),)
)
page = layouts.layout(layouts.section("Your notes", beside=actions))
await context.respond(page)
```

## One object, many people

You add one object, such as `Rules()`, and it serves everybody. For each click, Phobos makes a copy of it and works with that. So in a method, you can write to `self` without disturbing somebody else. It also means that nothing stays there until the next click. What has to stay belongs into the state, or into your database.

Buttons, menus and forms can use the same things as commands: [shared values](shared-values.md) such as a database, `ephemeral=True`, and [a handler for errors](errors-and-logging.md#handle-an-error-yourself) of their own. [Plugins](plugins.md) have the same decorators as the bot.

Do you work without `bot.Bot`? Then a [`components.ComponentRegistry`][phobos.components.ComponentRegistry] finds the code for each click. [`examples/buttons.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/buttons.py) is a whole program with one.

## What goes wrong

### `Someone used the button or the form 'hello', but this registry does not have it.`

This stands in the log, and Discord tells the person that it did not work. A class needs `app.add_component(Hello())`. If the button comes from a plugin, the plugin must be loaded. If you have renamed it, the old messages still carry the old name.

### `This button is out of date.`

The person reads this, and the log says `Its data does not fit Order any more`. A field of the state has another name or another type now, or it is gone. To give a field a new name only in your code, keep the old one for the button: `price: int = msgspec.field(name="coins")`.

### `A form must be the first answer, and there is one already.`

Either your code called `context.respond` before `context.open_form`, or it took more than two seconds. Open the form first.

### `Discord cannot open a form from another form.`

Answer the first form with a button. That button can open the second one.

### `The button 'note' has a custom_id of 281 characters, but Discord allows 100.`

The `custom_id` is the place in the button where the name and the state travel. This state is too large for it. Store the data yourself, and put its number into the state.

### `it cannot carry Order. 'message' holds Message, which cannot travel.`

A state takes no objects from Discord. Use the ID, such as `message_id: models.Snowflake`.

### `only_for takes a models.User, a models.Member that has its user, or the ID of a person as a number.`

You have given it `None`. That happens with `context.member` in a direct message. Take `context.user`.

### `pay: it wants the state Order, but the decorator names none.`

The class of the state is the third argument: `@app.button("pay", "Pay", Order)`. In a class, the error is `it has Order in its brackets, but it has no state_type`. Write both there: `components.Button[Order]` and `state_type = Order`.

### A click does nothing, and the log is empty

Then the click did not reach Phobos, or something stops the whole program, such as `time.sleep`. [Interactions](../how-it-works/interactions.md#discord-says-that-the-app-did-not-respond) has the list of reasons.

--8<-- "help.md"

## Next

- [Messages and layouts](layouts.md): what else can stand around your buttons
- [Permissions and checks](permissions-and-checks.md): who may click
- [Testing](testing.md): try your buttons without Discord
