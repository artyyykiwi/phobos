# Buttons, menus and forms

A message can carry buttons and menus, and a click can open a form that asks for more. This guide shows how to make each of them, how they remember what they are about, and what to do when one stays silent. Discord's word for a part of a message is component, so in Phobos all of this is in `components`.

Have you never made a button? [The tutorial](../tutorial/buttons-and-forms.md) builds a small example step by step.

## A button

This bot answers `/greet` with a button. Whoever clicks it gets a hello:

=== "Function"

    ```python title="bot.py"
    import os

    from phobos import bot
    from phobos import components
    from phobos import interactions
    from phobos import layouts

    app = bot.Bot(os.environ["DISCORD_TOKEN"])


    @app.button("hello", "Say hello", components.Empty)
    async def hello(
        context: interactions.Context, state: components.Empty
    ) -> None:
        await context.respond(f"Hello {context.user.mention}!")


    @app.command()
    async def greet(context: interactions.Context) -> None:
        """Get a button."""
        row = layouts.row(hello.build(components.Empty()))
        await context.respond("Click it.", components=[row])


    app.run()
    ```

=== "Class"

    ```python title="bot.py"
    import os
    from typing import override

    from phobos import bot
    from phobos import commands
    from phobos import components
    from phobos import interactions
    from phobos import layouts

    app = bot.Bot(os.environ["DISCORD_TOKEN"])


    class Hello(components.Button[components.Empty]):
        name = "hello"
        label = "Say hello"
        state_type = components.Empty

        @override
        async def click(
            self, context: interactions.Context, state: components.Empty
        ) -> None:
            await context.respond(f"Hello {context.user.mention}!")


    class Greet(commands.Command):
        name = "greet"
        description = "Get a button"

        @override
        async def run(self, context: interactions.Context) -> None:
            row = layouts.row(Hello.build(components.Empty()))
            await context.respond("Click it.", components=[row])


    app.add_component(Hello())
    app.add(Greet())

    app.run()
    ```

There are three steps:

1. **Say what a click does.** The button has a name, a label and a place for data. The name is `"hello"`. Nobody sees it, but Discord sends it back with every click, and so Phobos finds your code. The label is the text on the button. `components.Empty` says that this button carries no data.
2. **Make one for a message.** `hello.build(...)` returns the button itself.
3. **Put it into a row.** [`layouts.row`][phobos.layouts.row] holds up to five buttons. A message takes up to five rows, and [a layout](layouts.md#a-layout) takes more.

A name has 1 to 32 English letters, digits, `-` or `_`. Choose one that you will not change, because the buttons on old messages look for it, even after years.

[`Bot.button`][phobos.bot.Bot.button] has a `style` too. `models.ButtonStyle.PRIMARY` stands out, `SUCCESS` is for a yes, and `DANGER` is for what nobody can undo. Without one, a button is `SECONDARY`, which is grey.

```python
@app.button(
    "delete", "Delete", components.Empty, style=models.ButtonStyle.DANGER
)
async def delete(
    context: interactions.Context, state: components.Empty
) -> None:
    await context.update("It is gone.")
```

A button that opens a website needs no code. The bot does not hear of its clicks:

```python
website = models.Button(
    label="Website",
    url="https://example.com",
    style=models.ButtonStyle.LINK,
)
await context.respond("Read more:", components=[layouts.row(website)])
```

`build` returns a [`models.Button`][phobos.models.Button] as well. Change a copy of it if you want an emoji, or a grey button that nobody can click:

```python
button = models.replace(
    delete.build(components.Empty()),
    emoji=models.PartialEmoji(name="\N{WASTEBASKET}"),
    disabled=True,
)
```

## Three ways to answer a click

In a command, there is one way to answer. After a click, there are three. The frames show what the person sees:

<figure class="diagram">
--8<-- "docs/assets/diagrams/click-answers.svg"
</figure>

- `context.respond("...")` sends a new message. With `private=True`, only the person who clicked reads it.
- `context.update("...")` changes the message with the button. The message then looks exactly like the new one. So a button that you do not name goes away.
- `context.open_form(...)` opens [a form](#a-form).

You can also do nothing. Then the message stays as it is, and nobody sees an error.

`update` is the easy way to a button that works only once:

```python
@app.button("claim", "I do it", components.Empty)
async def claim(
    context: interactions.Context, state: components.Empty
) -> None:
    await context.update(f"{context.user.mention} takes care of it.")
```

To keep the buttons, name them again: `context.update("...", components=[row])`. If one should stay but turn grey, name a copy of it with `disabled=True`, as above.

Two people can click at the same moment. Then your function runs twice. If only one of them may win, let your database decide who was first.

## A button that remembers

The function of a button runs for every message that has one. How does it know which order to pay, or whose game this is? Put the answer into the button. It is called the state, and it is a small class of your own:

```python
class Order(models.Model, frozen=True, kw_only=True):
    """What the button is about."""

    buyer_id: models.Snowflake
    coins: int


@app.button("pay", "Pay", Order)
async def pay(context: interactions.Context, state: Order) -> None:
    if context.user.id != state.buyer_id:
        raise errors.CheckFailedError("This is not your order.")
    await context.update(f"You paid {state.coins} coins.")


@app.command()
async def buy(context: interactions.Context, coins: int) -> None:
    """Buy some coins."""
    order = Order(buyer_id=context.user.id, coins=coins)
    row = layouts.row(pay.build(order))
    await context.respond("Ready?", components=[row])
```

`Order` stands in the place of `components.Empty`, and `build` gets an order. After the click, `state` is that order again.

The first two lines of `pay` are important. **Everybody who sees a button can click it.** If it belongs to one person, put their ID into the state and compare it. The text in [`errors.CheckFailedError`][phobos.errors.CheckFailedError] goes to the person who clicked, and nobody else sees it. For buttons that only moderators may use, take the checks from [Permissions and checks](permissions-and-checks.md). They run again at every click.

The state travels in the message itself and not in the memory of your bot. So the button works after a restart, and next year too. [How that looks in bytes](../how-it-works/interactions.md#a-place-for-data-in-every-button) is another page. For your code, four rules follow:

- **Only small and simple things fit.** Use IDs, numbers, text, times, enums and tuples of them. There is space for about 7 IDs or 60 letters. For more, store it yourself and put only its number into the state.
- **It is no place for a secret.** The state is written in another form, but it is not encrypted.
- **A new field needs a default.** Then the old buttons still work. If you rename or remove a field, their buttons stop, and the person reads "This button is out of date."
- **There is no timeout.** A button works until you remove it, or until its function says no.

For a button that ends, put the time into the state:

```python
class Raffle(models.Model, frozen=True, kw_only=True):
    ends_at: datetime.datetime


@app.button("join", "Join", Raffle)
async def join(context: interactions.Context, state: Raffle) -> None:
    if datetime.datetime.now(datetime.UTC) > state.ends_at:
        await context.update("This raffle is over.")
        return
    await context.respond("Good luck!", private=True)
```

## A menu

A menu lets people pick from a list. Menus exist only as classes. Instead of `click`, you write `pick`, and it also gets the `values`:

```python
class Color(components.Menu[components.Empty]):
    name = "color"
    state_type = components.Empty
    placeholder = "Pick a color"
    choices = {"Red": "FF0000", "Green": "00FF00"}

    @override
    async def pick(
        self,
        context: interactions.Context,
        state: components.Empty,
        values: Sequence[str],
    ) -> None:
        await context.update(f"The code of your color is {values[0]}.")


app.add_component(Color())


@app.command()
async def color(context: interactions.Context) -> None:
    """Pick a color."""
    row = layouts.row(Color.build(components.Empty()))
    await context.respond("Which one?", components=[row])
```

People read "Red", and your code gets `"FF0000"`. If both are the same, a list is enough: `choices = ["Red", "Green"]`. There can be up to 25. A menu stands alone in its row.

Are the choices different each time? Leave them out of the class, and give them to `build`:

```python
class Song(components.Menu[components.Empty]):
    name = "song"
    state_type = components.Empty
    max_values = 3

    @override
    async def pick(
        self,
        context: interactions.Context,
        state: components.Empty,
        values: Sequence[str],
    ) -> None:
        await context.update(f"Next: {', '.join(values)}")


menu = Song.build(components.Empty(), choices=["Moonlight", "Orbit"])
```

`max_values` lets people pick several at once, and `min_values` says how many they must pick at least. If `build` gets fewer choices than that, it raises an error. `values` always holds what they picked, in a tuple. With `min_values = 0`, it can be empty.

Each line can also have a small text below it, or an emoji. For that, give a copy of the menu its [`models.SelectOption`][phobos.models.SelectOption] objects:

```python
orbit = models.SelectOption(
    label="Orbit", value="orbit", description="Slow, 4 minutes"
)
moonlight = models.SelectOption(
    label="Moonlight", value="moonlight", description="Fast, 2 minutes"
)
menu = models.replace(menu, options=(orbit, moonlight))
```

Discord can also fill a menu by itself, with the people, roles or channels of the server. Say which `kind` you want:

```python
class Winner(components.Menu[components.Empty]):
    name = "winner"
    state_type = components.Empty
    kind = components.MenuKind.USER

    @override
    async def pick(
        self,
        context: interactions.Context,
        state: components.Empty,
        values: Sequence[str],
    ) -> None:
        await context.update(f"{self.users[0].mention} wins!")
```

| `kind` | What people pick | Where you find it |
| --- | --- | --- |
| `TEXT` | your own `choices` | `values` |
| `USER` | people | `self.users` |
| `ROLE` | roles | `self.roles` |
| `MENTIONABLE` | people and roles | `self.users` and `self.roles` |
| `CHANNEL` | channels | `self.channels` |

## A form

A form opens in front of the person and asks up to five questions. Discord calls it a modal. It opens after a command or after a click:

=== "Function"

    ```python
    @app.form(
        "report",
        "Report a problem",
        components.Empty,
        fields={
            "text": components.TextField("What happened?", long=True),
            "urgent": components.CheckField("It is urgent"),
        },
    )
    async def report(
        context: interactions.Context,
        state: components.Empty,
        text: str,
        urgent: bool,
    ) -> None:
        print("Urgent:" if urgent else "Later:", text)
        await context.respond("Thank you.", private=True)


    @app.command()
    async def problem(context: interactions.Context) -> None:
        """Tell us what does not work."""
        await context.open_form(report.build(components.Empty()))
    ```

    Each field has a name. The answer comes in the parameter with the same name.

=== "Class"

    ```python
    class Report(components.Form[components.Empty]):
        name = "report"
        title = "Report a problem"
        state_type = components.Empty
        text = components.TextField("What happened?", long=True)
        urgent = components.CheckField("It is urgent")

        @override
        async def submit(
            self, context: interactions.Context, state: components.Empty
        ) -> None:
            print("Urgent:" if self.urgent else "Later:", self.text)
            await context.respond("Thank you.", private=True)


    app.add_component(Report())


    @app.command()
    async def problem(context: interactions.Context) -> None:
        """Tell us what does not work."""
        await context.open_form(Report.build(components.Empty()))
    ```

    In the class, `text` is the question. In `submit`, `self.text` is the answer.

There are four kinds of fields:

| Field | What the person sees | What you get |
| --- | --- | --- |
| [`TextField`][phobos.components.TextField] | a line for text, or a big box with `long=True` | `str` |
| [`ChoiceField`][phobos.components.ChoiceField] | a list with `choices` | `str` |
| [`CheckField`][phobos.components.CheckField] | a box for yes or no | `bool` |
| [`FileField`][phobos.components.FileField] | a place for files | all files |

A field must have an answer, unless you write `required=False`. Then you get an empty text or no files. Only a `CheckField` never needs one. The reference has more settings for each field, such as `max_length` and `placeholder` for a text.

A `FileField` takes one file, or up to ten with `max_files`. You get a [`models.Attachment`][phobos.models.Attachment] for each. The type of the parameter is `Sequence[models.Attachment]`, also for one file. [Take a file](commands.md#take-a-file) shows how to read what is inside.

Phobos checks the answers again when they arrive, because somebody can use a changed app. For a rule of your own, raise [`errors.BadValueError`][phobos.errors.BadValueError]. The person reads its text:

```python
@app.form(
    "age",
    "Your age",
    components.Empty,
    fields={"age": components.TextField("How old are you?")},
)
async def ask_age(
    context: interactions.Context, state: components.Empty, age: str
) -> None:
    if not age.isdecimal():
        raise errors.BadValueError("Write your age as a number.")
    await context.respond(f"You are {int(age)} years old.", private=True)
```

The form is closed by then, so the person has to open it again.

A form can have a state, just as a button does. And if it came from a button, `context.update` in the form changes the message with that button. So a button "Edit" can open a form, and the form writes the new text into the message. But the form always opens empty. Phobos cannot put the old text into it.

!!! tip "Open the form before slow work"

    A form must be the first answer, and it has to open within two seconds. Read from your database when the person sends the form, and not before it opens.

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
async def rules(context: interactions.Context) -> None:
    """Read the rules."""
    await Rules().open(context)
```

Only the person who opened the pages can turn them. `for_everyone = True` changes that. A page can also be a whole [`layouts.Message`](layouts.md), with embeds and pictures.

## One object, many people

You add one object, such as `Color()`, and it serves everybody. For each click, Phobos makes a copy of it and works with that. So in a method, you can write to `self` without disturbing somebody else. It also means that nothing stays there until the next click. What has to stay belongs into the state, or into your database.

Buttons, menus and forms can use the same things as commands: [shared values](shared-values.md) such as a database, `checks=`, `ephemeral=True`, and [a handler for errors](errors-and-logging.md#handle-an-error-yourself) of their own. [Plugins](plugins.md) have the same decorators as the bot.

Do you work without `bot.Bot`? Then a [`components.ComponentRegistry`][phobos.components.ComponentRegistry] finds the code for each click. [`examples/buttons.py`](https://github.com/artyyykiwi/phobos/blob/main/examples/buttons.py) is a whole program with one.

## What goes wrong

### `Someone used the button or the form 'hello', but this registry does not have it.`

This stands in the log, and Discord tells the person that it did not work. A class needs `app.add_component(Hello())`. If the button comes from a plugin, the plugin must be loaded. If you have renamed it, the old messages still carry the old name.

### `This button is out of date.`

The person reads this, and the log says `Its data does not fit Order any more`. A field of the state has another name or another type now, or it is gone. To give a field a new name only in your code, keep the old one for the button: `payer_id: models.Snowflake = msgspec.field(name="buyer_id")`.

### `A form must be the first answer, and there is one already.`

Either your code called `context.respond` before `context.open_form`, or it took more than two seconds. Open the form first.

### `Discord cannot open a form from another form.`

Answer the first form with a button. That button can open the second one.

### `The button 'note' has a custom_id of 281 characters, but Discord allows 100.`

The `custom_id` is the place in the button where the name and the state travel. This state is too large for it. Store the data yourself, and put its number into the state.

### `it cannot carry Order. 'message' holds Message, which cannot travel.`

A state takes no objects from Discord. Use the ID, such as `message_id: models.Snowflake`.

### `the name 'open' is taken by hello.`

Two buttons, menus or forms have the same name. They share one list, so also a menu and a form need different names.

### `a button cannot stand in components, only in layouts.row or layouts.section(beside=...)`

`components=` takes rows. Write `components=[layouts.row(button)]`.

### `Rate: it has no state_type.`

A class needs the state twice: in the brackets for your editor, and as `state_type` for Phobos. Write both: `components.Button[Order]` and `state_type = Order`.

### A click does nothing, and the log is empty

Then the click did not reach Phobos, or something stops the whole program, such as `time.sleep`. [Interactions](../how-it-works/interactions.md#discord-says-that-the-app-did-not-respond) has the list of reasons.

--8<-- "help.md"

## Next

- [Messages and layouts](layouts.md): what else can stand around your buttons
- [Permissions and checks](permissions-and-checks.md): who may click
- [Testing](testing.md): try your buttons without Discord
