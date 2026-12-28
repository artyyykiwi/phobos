# Settings and storage

Two things are left before your bot can run for months. Films must survive a restart, and what you may want to change should not be hidden in the code. At the end, the bot also reminds people of the film night, every week.

You need the four files from the end of [One file for each feature](plugins.md). The two files in `features` stay as they are. All files are [at the end of this page](#all-files).

## A file for the settings

Make a file `bot.toml` beside `bot.py`:

```toml title="bot.toml"
--8<--
film-bot/bot.toml
--8<--
```

TOML is a simple language for settings: a name, `=`, and a value. Text stands between quotes, and numbers do not. `[reminder]` starts a group.

- `database` is the file for the films.
- `channel` is the ID of the channel for the reminder. Put the ID of your film channel here. [This is how you copy it](../how-it-works/ids-and-permissions.md#try-it-with-your-own-id).
- `weekday` and `hour` say when the reminder comes. Monday is 1, and Friday is 5.
- `zone` is your time zone. [Wikipedia](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones) lists the names.

In the program, two classes describe the file:

```python
class Reminder(models.Model, frozen=True, kw_only=True):
    """When and where the bot reminds people of the film night."""

    channel: models.Snowflake
    weekday: int = 5
    hour: int = 18
    zone: str = "UTC"


class Config(models.Model, frozen=True, kw_only=True):
    """What is in `bot.toml`."""

    database: str = "films.db"
    reminder: Reminder


config = settings.load("bot.toml", Config)
```

[`settings.load`][phobos.settings.load] reads the file and gives you an object. `config.reminder.hour` is then the number 18. Your editor knows all names, and a mistake in the file stops the bot at the start, with a sentence that says where it is.

A value with `=` has a default, so the file may leave it out. `channel` has none, so it must be there. The guide about [settings](../guides/settings.md) has everything else.

## The token stays secret

The token does not belong into `bot.toml`. `bot.Bot()` takes it from the environment, as before. So you can show your settings to everybody.

But you can stop typing the token into each new terminal. Make a file with the name `.env`, and write one line into it, with your token behind the `=` and without quotes:

```text
DISCORD_TOKEN=
```

Then start the bot like this:

```bash
uv run --env-file .env bot.py
```

If your terminal still has a token from before, that one counts, and not the one in the file. So open a new terminal for this.

!!! danger "Keep .env to yourself"

    This file holds the real token. Never send it to anybody, and never put it on GitHub. If you use Git, make a file `.gitignore` before your first commit, with the lines `.env`, `films.db` and `.venv`.

Does your bot need another secret one day, such as the key for a website about films? Put it into `.env` too. In `bot.toml`, write only its name, as in `key = "${FILM_KEY}"`, and give it the type [`models.Secret`][phobos.models.Secret] in the class. If you print it by accident, you see `Secret('***')` and not the key.

## Keep the films in a database

A database is a file made for data. Python can work with one kind without installing anything. It is called SQLite, and the module is `sqlite3`.

The new `storage.py` has the same class with the same methods, so the plugins do not notice the change. This is the whole file:

```python title="storage.py"
--8<--
film-bot/storage.py:3
--8<--
```

What is new to you is probably SQL, the language of databases. There are five kinds of sentences in it here:

- `CREATE TABLE IF NOT EXISTS` makes a table, and only the first time. A table is like a sheet of paper with columns.
- `INSERT INTO` writes a new row. With `RETURNING number`, it tells you which number the film got.
- `SELECT` reads rows.
- `DELETE` removes rows. `ON DELETE CASCADE` says that the votes and comments of a film go with it.
- `PRAGMA` changes how SQLite works. `foreign_keys = ON` is needed here, because SQLite ignores the part with `CASCADE` without it.

`with self._database:` saves the changes when the block is done. If something fails in the middle, nothing of it is saved.

Always write `?` for a value, and give the values separately. Never put them into the text with an f-string. Otherwise somebody can add a film whose title is really a command for your database.

`AUTOINCREMENT` gives each film a number that no other film has ever had. So an old button can never mean a new film.

`bot.py` now makes the object with the name of the file:

```python
import storage

films = storage.Films("films.db")
app.share(storage.Films, films)
```

!!! note "Is it fast enough?"

    While Python waits for SQLite, the bot does nothing else. For a list of films, that takes a few thousandths of a second, and nobody notices. If your bot has a big database or one on another computer, take a library that works with `await`. [Shared values](../guides/shared-values.md) shows how to share it.

## A reminder every week

```python
@app.daily(datetime.time(18, tzinfo=zoneinfo.ZoneInfo("Europe/Berlin")))
async def remind() -> None:
    """Reminds people of the film night on Fridays."""
    now = datetime.datetime.now(zoneinfo.ZoneInfo("Europe/Berlin"))
    if now.isoweekday() == 5:
        await app.rest.send_message(channel_id, "Film night is today.")
```

`@app.daily` runs a function every day at the same time. The function looks if today is the right day. The real one, below, takes the time from the settings and names the film with the most votes.

For something that should happen more often, there is `@app.every(hours=1)`, or `minutes=10`.

A timer has no `context`, because nobody has used a command. So it writes with `app.rest`, which can send a message to every channel whose ID you know. If the bot is off at that hour, this reminder does not come. [Timers](../guides/timers.md) has more ways to say when.

The time zones come from your computer. Windows has no such list, and small servers often have none, so add one:

=== "uv"

    ```bash
    uv add tzdata
    ```

=== "pip"

    ```bash
    pip install tzdata
    ```

## All files

`bot.toml` and `storage.py` are above. This is the new `bot.py`:

```python title="bot.py"
--8<--
film-bot/bot.py:3
--8<--
```

The two files in `features` are the same as on the last page:

??? note "The files in features"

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

Start the bot, add a film, stop the bot, and start it again. The film is still there, and so are the votes.

## What goes wrong

### `The bot has no token. Set the environment variable DISCORD_TOKEN, or write bot.Bot(token).`

The program does not know the token. Did you start it with `--env-file .env`? If you do not use that file, give the token to the terminal as in [Your first bot](first-bot.md#7-start-it).

### ``bot.toml: `reminder.wekday` is unknown. Did you mean weekday?``

A name in the file is not in the class. Mostly it is a typing mistake.

### `bot.toml: Nobody can read this as TOML. Invalid value (at line 7, column 8).`

Look at this line. Usually the quotes around a text are missing.

### `bot.toml: No such file or directory. Phobos looked in ...`

The file is not in the folder where your terminal is. Go there with `cd my-bot`. The end of the line says where Phobos has looked.

### `error: No environment file found at: .env`

There is no `.env` in this folder. Some editors save it as `.env.txt`, so look at the whole name.

### `ZoneInfoNotFoundError: 'No time zone found with key Europe/Berlin'`

Python has no list of time zones. Add `tzdata` as above. If you have it, look for a typing mistake in the name.

### `sqlite3.OperationalError: table films has no column named year`

You added a column to `CREATE TABLE`, but the table was there already, and SQL does not change it. If you do not need the old films, stop the bot and delete `films.db`. If you do, `ALTER TABLE films ADD COLUMN year INTEGER` adds the column to the old table.

### The reminder does not come

- Is it the right day, and was the bot running at that hour?
- Does the log show an error at that time?
- `404, code 10003. Unknown Channel` means that `channel` in `bot.toml` is not the ID of a channel. `403` means that the bot may not write there.

--8<-- "help.md"

## Next

Your bot is complete. Before you let it run alone, the [next page](testing.md) shows how to test it without opening Discord.
