# Test your bot

You change one thing, and something else stops working. To notice that, you would have to try every command after each change. Tests do it for you, in less than a second, without Discord and without a token.

You need all files from the end of [Settings and storage](settings-and-storage.md). This page adds one more, and the others stay as they are.

## Install pytest

[pytest](https://docs.pytest.org/) finds your tests and runs them. `pytest-asyncio` lets it run functions with `async`. Both are only for you and not for the bot, and `--dev` says so:

=== "uv"

    ```bash
    uv add --dev pytest pytest-asyncio
    ```

=== "pip"

    ```bash
    pip install pytest pytest-asyncio
    ```

Then add these lines to the end of your `pyproject.toml`:

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
pythonpath = ["."]
```

The first setting is for tests with `async`. The second one only keeps `pytest-asyncio` from printing a warning. The third one lets a test import `storage` and `features`.

## The first test

A test is a function whose name starts with `test_`. It does something and then says with `assert` what must be true:

```python
import storage


def test_a_second_vote_takes_the_first_one_back() -> None:
    database = storage.Films(":memory:")
    film = database.add("Robot Soup", "Comedy", 95)

    database.vote(film.number, 1)
    assert database.find(film.number).votes == {1}

    database.vote(film.number, 1)
    assert database.find(film.number).votes == set()
```

`":memory:"` is a special name for SQLite. It makes a database without a file, which is gone after the test. So every test starts with an empty list, and your real films are safe.

This test needs no Discord at all. That is the good side of a file like `storage.py`: the easiest things to test are those that know nothing about Discord.

## Use a command

[`testing.run`][phobos.testing.run] uses a command as a person would, with its checks and its limits:

```python
import storage
from features import films


async def test_add_shows_the_card() -> None:
    ada = testing.FakeContext(
        shared={storage.Films: storage.Films(":memory:")}
    )
    answers = await testing.run(films.add, ada, title="Robot Soup", minutes=95)
    card = answers[0].message.embeds[0]
    assert card.title == "Robot Soup"
```

- [`testing.FakeContext`][phobos.testing.FakeContext] is somebody who uses the command. `shared` holds what `app.share` gives in the real bot.
- `films.add` is the command from `features/films.py`. After it come the options by their names.
- `testing.run` returns a list of all answers. Each one has `content`, the text, and `message`, the whole message. `is_private` says whether only that person can see it.

## Who may do what

A person in a test may do nothing special. If you want a moderator, say what they are allowed to do:

```python
moderator = testing.FakeContext(allowed=permissions.Permissions.MANAGE_GUILD)
```

So you can test both sides: a moderator can take a film off the list, and nobody else can. The second one matters more. If you delete the rule by accident, everything still works, and only a test notices.

## When a command asks Discord

`/notify` looks for a role of the server. In a test there is no Discord, so the test says which server it is:

```python
from features import night


async def test_notify_gives_the_role() -> None:
    role = models.Role(id=models.Snowflake(7), name=night.ROLE)
    server = models.Guild(id=models.Snowflake(2), name="Mars", roles=(role,))
    ada = testing.FakeContext(guild=server)

    await testing.run(night.notify, ada)

    call = ada.rest.calls[-1]
    assert call.name == "add_guild_member_role"
    assert call.arguments == (server.id, ada.user.id, role.id)
```

- `guild=server` is the server that `fetch_guild` returns, with its roles.
- `ada.rest.calls` lists everything that the command wanted from Discord, in the right order. The last call here gives the role 7 to the person in server 2.

For everything else that a command asks, there is `ada.rest.answers`. You do not have to know the names: run the test, and the error tells you the line to write.

Nothing of this leaves your computer. So you can also test a command that bans somebody or deletes a channel, and nobody is hurt.

## Buttons and forms

[`testing.click`][phobos.testing.click] clicks a button. Give it the button, the context and what the button carries:

```python
from features import films


async def test_the_button_opens_the_form() -> None:
    ada = testing.FakeContext()
    await testing.click(films.write, ada, films.Place(film=1))
    assert ada.form is not None
    assert ada.form.title == "Your comment"
```

`ada.form` is the form that opened.

This works for `vote` too, if the context has `shared`, as for a command. Still, keep the function of a button short, and put the work into a method. `vote` only calls `films.vote(...)`, and the first test on this page tests exactly that. The guide shows [how to test a form](../guides/testing.md#buttons-and-forms).

## The whole file

Make a folder `tests` beside `bot.py`, and save this as `test_films.py` in it:

```python title="tests/test_films.py"
from phobos import models
from phobos import permissions
from phobos import testing

from features import films
from features import night
import storage

MODERATOR = permissions.Permissions.MANAGE_GUILD
NOBODY = permissions.Permissions(0)


def make_context(
    allowed: permissions.Permissions = NOBODY,
) -> testing.FakeContext:
    """Returns a person in a server, with an empty list of films."""
    return testing.FakeContext(
        allowed=allowed, shared={storage.Films: storage.Films(":memory:")}
    )


def test_a_second_vote_takes_the_first_one_back() -> None:
    database = storage.Films(":memory:")
    film = database.add("Robot Soup", "Comedy", 95)

    database.vote(film.number, 1)
    assert database.find(film.number).votes == {1}

    database.vote(film.number, 1)
    assert database.find(film.number).votes == set()


async def test_add_shows_the_card() -> None:
    answers = await testing.run(
        films.add, make_context(), title="Robot Soup", minutes=95
    )
    card = answers[0].message.embeds[0]
    assert card.title == "Robot Soup"


async def test_only_a_moderator_may_take_a_film_off() -> None:
    ada = make_context()
    await testing.run(films.add, ada, title="Robot Soup", minutes=95)

    answers = await testing.run(films.watched, ada, film=1)
    assert answers[0].is_private
    assert "You need these permissions" in answers[0].content


async def test_a_moderator_may_take_a_film_off() -> None:
    ada = make_context(MODERATOR)
    await testing.run(films.add, ada, title="Robot Soup", minutes=95)

    answers = await testing.run(films.watched, ada, film=1)
    assert answers[0].content == "**Robot Soup** is off the list."


async def test_the_button_opens_the_form() -> None:
    ada = make_context()
    await testing.click(films.write, ada, films.Place(film=1))
    assert ada.form is not None
    assert ada.form.title == "Your comment"


async def test_notify_gives_the_role() -> None:
    role = models.Role(id=models.Snowflake(7), name=night.ROLE)
    server = models.Guild(id=models.Snowflake(2), name="Mars", roles=(role,))
    ada = testing.FakeContext(guild=server)

    await testing.run(night.notify, ada)

    call = ada.rest.calls[-1]
    assert call.name == "add_guild_member_role"
    assert call.arguments == (server.id, ada.user.id, role.id)
```

`make_context` is a helper for the tests. It saves you from writing the same lines again and again.

Run them all:

```bash
uv run pytest
```

At the end of the output, you want to see this:

```text
6 passed in 0.20s
```

Now try if the tests are worth something. Remove `needs=MODERATOR` above `watched`, and run them again. One of them must fail. A test that never fails tells you nothing, so do this once with every new test.

??? note "All other files of the bot"

    ```python title="storage.py"
    --8<--
    film-bot/storage.py:3
    --8<--
    ```

    ```python title="features/films.py"
    --8<--
    film-bot/features/films.py:3
    --8<--
    ```

    ```python title="features/night.py"
    --8<--
    film-bot/features/night.py:3
    --8<--
    ```

    ```toml title="bot.toml"
    --8<--
    film-bot/bot.toml
    --8<--
    ```

    ```python title="bot.py"
    --8<--
    film-bot/bot.py:3
    --8<--
    ```

## What a test cannot tell you

A test shows that your code does what you meant. It cannot show that the bot has the permission to make a role, or that a message looks good on a phone. So try each new feature once in Discord, best in a small server of your own.

The guide about [testing](../guides/testing.md) has more: chat commands, listeners, cooldowns, and errors that Discord could send.

## What goes wrong

### `async def functions are not natively supported.`

pytest does not know what to do with `async`. Install `pytest-asyncio`, and look if `asyncio_mode = "auto"` is in your `pyproject.toml`.

### `ModuleNotFoundError: No module named 'features'`

Look if `pythonpath = ["."]` is in your `pyproject.toml`, and run pytest in the folder `my-bot`.

### `/add wants 'films', but no Films was shared.`

The command needs a shared value. Give it to the context: `testing.FakeContext(shared={storage.Films: storage.Films(":memory:")})`.

### `get_guild_channels asks Discord for something, and the test gives no answer.`

The end of this text has the line that your test needs: `context.rest.answers["get_guild_channels"] = ...`. A test for `/setup` needs it.

### `BadValueError: add needs 'minutes'.`

You left out an option that people must fill in. The same error comes for a value that Discord would refuse, such as 900 minutes.

### The bot starts when I run the tests

One of your tests imports `bot.py`, and its last line starts the bot. Import only `storage` and the plugins.

--8<-- "help.md"

## Next

The bot works, and you can prove it. The [last page](running-it.md) lets it run day and night on a server.
