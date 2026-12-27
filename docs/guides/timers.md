# Timers

Most of the time, a bot waits until somebody does something. A timer lets it do something by itself: every ten minutes, or each day at nine. This page also shows how to do something once, later, so that it survives a restart.

## The smallest timer

```python title="bot.py"
import datetime
import os

from phobos import bot

CHANNEL_ID = 1100000000000000000  # The ID of a channel of yours.

app = bot.Bot(os.environ["DISCORD_TOKEN"])


@app.every(datetime.timedelta(hours=1))
async def remind_to_drink() -> None:
    await app.rest.send_message(CHANNEL_ID, "Drink some water.")


app.run()
```

`datetime.timedelta` is Python's word for a length of time. You can also write `minutes=10`, `seconds=30`, or several together: `hours=1, minutes=30`.

A timer has no `context`, because nobody has asked for anything. So the function has no parameters, and it needs the ID of a channel. [This is how you copy it](../how-it-works/ids-and-permissions.md#try-it-with-your-own-id).

Do you want it in a class? A [plugin](plugins.md) can have timers too. There, the mark is called `tasks.every`:

=== "Function"

    ```python
    @app.every(datetime.timedelta(minutes=10))
    async def report() -> None:
        print("Ten minutes are over.")
    ```

=== "Class"

    ```python
    class Reports(plugins.Plugin):
        name = "reports"

        @tasks.every(datetime.timedelta(minutes=10))
        async def report(self) -> None:
            print("Ten minutes are over.")
    ```

    The timer starts when the bot loads the plugin, and it ends when the plugin unloads.

## When the first run comes

The first run comes after one interval, not at once. With `hours=1`, the bot is online for an hour before anything happens. If it should also happen at the start, call the function yourself:

```python
@app.every(datetime.timedelta(hours=1))
async def load_prices() -> None:
    print("The prices are new.")


async def prepare() -> None:
    await load_prices()


app.run(prepare)
```

`app.run` calls `prepare` once, before the bot connects. The mark above `load_prices` does not change the function, so you can still call it like any other.

The timers start a moment before the bot is connected. With an interval of some seconds, the first run can be too early for `app.me` or for [the cache](cache.md). REST calls such as `app.rest.send_message` work from the start.

??? question "How do I start a timer only when the bot is online?"

    Leave out the mark, and add the timer in a handler for `events.Ready`:

    ```python
    async def show_name() -> None:
        print("I am", app.me.username)


    name_timer = tasks.Timer(
        tasks.Every(datetime.timedelta(seconds=10)), show_name
    )


    @app.listen()
    async def start_timer(event: events.Ready) -> None:
        app.add_timer(name_timer)
    ```

    `events.Ready` can come again after a long break. Then the timer runs already, and a second start does nothing.

## Every day at nine

```python
@app.daily(datetime.time(9, tzinfo=zoneinfo.ZoneInfo("Europe/Berlin")))
async def good_morning() -> None:
    await app.rest.send_message(channel_id, "Good morning.")
```

`zoneinfo` is a part of Python, so write `import zoneinfo` at the top. The time needs a time zone, because nine o'clock in Berlin is not nine o'clock in Tokyo. Your server is maybe in a third place. On [Wikipedia's list](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones), you find the name of yours. For a time that is the same all year and everywhere, take `tzinfo=datetime.UTC`.

In many countries, people set the clocks one hour forward in spring and back in autumn. The timer follows them, so nine stays nine. In spring, one hour is left out in that night, and a timer in this hour runs one hour later. In autumn, one hour comes twice, and the timer runs only the first time.

??? question "How do I run it several times a day?"

    Write several marks, one above the other:

    ```python
    @app.daily(datetime.time(8, tzinfo=datetime.UTC))
    @app.daily(datetime.time(12, 30, tzinfo=datetime.UTC))
    @app.daily(datetime.time(20, tzinfo=datetime.UTC))
    async def feed_the_cat() -> None:
        print("Time for food.")
    ```

??? question "How do I run it only on Mondays?"

    Let it run every day, and look at the day first:

    ```python
    @app.daily(datetime.time(9, tzinfo=datetime.UTC))
    async def start_the_week() -> None:
        if datetime.datetime.now(datetime.UTC).weekday() == 0:
            print("It is Monday.")
    ```

    For Python, Monday is 0 and Sunday is 6.

## When a run takes long

Two runs of one timer never overlap. If the work takes longer than the interval, the moments in between are left out. Here the interval is 10 minutes, and the work takes 12. Time goes from top to bottom:

<figure class="diagram">
--8<-- "docs/assets/diagrams/timer-runs.svg"
</figure>

So the runs do not pile up, and the timer stays on its beat: 10:10, 10:30, 10:50. Other timers, commands and events go on in the meantime.

This works only as long as your function waits with `await`. `time.sleep(5)` or a long calculation stops the whole bot. Take `await asyncio.sleep(5)`, and put slow code without `await` into a thread:

```python
def count_primes() -> int:
    return sum(all(n % d for d in range(2, n)) for n in range(2, 3000))


@app.every(datetime.timedelta(hours=1))
async def calculate() -> None:
    number = await asyncio.to_thread(count_primes)
    print(number, "prime numbers")
```

If a website or a database does not answer, a run could wait for ever, and then no other one comes. Give it a limit:

```python
@app.every(datetime.timedelta(minutes=10))
async def look_for_news() -> None:
    async with asyncio.timeout(60):
        await asyncio.sleep(1)  # Ask the website here.
```

## When a run fails

An error ends only this one run. It goes to the log, and the timer runs again at the next moment:

```text
2026-12-27 10:10:00 ERROR   phobos.tasks     The timer look_for_news failed
```

Below this line, the log shows the error and the place in your code. You do not have to do anything for a short problem with the internet, because the next run tries again.

A [handler for errors](errors-and-logging.md) with `app.handles_errors` does not get these errors. It is for commands, where a person waits for an answer. If you want to do something about an error, catch it in the function.

## Once, but later

"Remind me in 20 minutes" is no timer, because it happens only once. The short way is to wait inside of the command:

```python
@app.command()
async def tea(context: interactions.Context) -> None:
    """Tell you when your tea is ready."""
    await context.respond("I will tell you in 4 minutes.")
    await asyncio.sleep(4 * 60)
    await context.respond(f"{context.user.mention} Your tea is ready.")
```

This is fine for a few minutes. But it has two limits. `context.respond` works for [15 minutes](../how-it-works/interactions.md#the-token-and-its-15-minutes), and what waits is only in memory. If you restart the bot, it is forgotten.

For everything longer, write down what to do and when. Then a timer looks every few seconds if something is due. This whole bot keeps its reminders in a file, with the database that comes with Python:

```python title="bot.py"
import datetime
import os
import sqlite3
import time
from typing import Annotated

from phobos import bot
from phobos import commands
from phobos import interactions

app = bot.Bot(os.environ["DISCORD_TOKEN"])
database = sqlite3.connect("reminders.db", autocommit=True)
database.execute(
    "CREATE TABLE IF NOT EXISTS reminders "
    "(due INTEGER, channel INTEGER, person INTEGER, text TEXT)"
)


@app.command()
async def remind(
    context: interactions.Context,
    minutes: Annotated[int, commands.integer("When", min_value=1)],
    text: Annotated[str, commands.string("Of what", max_length=200)],
) -> None:
    """Remind you of something later."""
    due = int(time.time()) + minutes * 60
    database.execute(
        "INSERT INTO reminders VALUES (?, ?, ?, ?)",
        (due, context.channel_id, context.user.id, text),
    )
    await context.respond(f"I will remind you <t:{due}:R>.")


@app.every(datetime.timedelta(seconds=10))
async def send_reminders() -> None:
    found = database.execute(
        "SELECT rowid, channel, person, text FROM reminders WHERE due <= ?",
        (time.time(),),
    ).fetchall()
    for number, channel, person, text in found:
        database.execute("DELETE FROM reminders WHERE rowid = ?", (number,))
        await app.rest.send_message(channel, f"<@{person}> {text}")


app.run()
```

- `due` is a moment as one number: the seconds since the year 1970. Discord shows `<t:...:R>` as "in 20 minutes", and it counts down by itself.
- The bot needs the permission to write in the channel, because the reminder is a normal message.
- The reminder is deleted before it is sent. If the bot has lost the permission, one reminder is lost, and the others still go out. The other way round, the broken one would come back every 10 seconds.
- If the bot was off when a reminder was due, it comes 10 seconds after the next start.

The same idea works for everything that ends later: a mute, a giveaway, a vote.

## What a restart does to a timer

A timer remembers nothing when the bot is off:

- `every` starts to count from zero. If you restart your bot each evening, a timer with `hours=24` never runs. Use `daily` for that.
- `daily` waits for the next time. If the bot is off at nine, this day is left out.

If a day must not be left out, save the date of the last run in a file, and look at it in `prepare`.

## Start and stop a timer yourself

A decorator is the short form of `app.add_timer`. It takes a [`tasks.Timer`][phobos.tasks.Timer], and it gives you a function that stops the timer and takes it away:

```python
async def tick() -> None:
    print("tick")


timer = tasks.Timer(tasks.Every(datetime.timedelta(seconds=10)), tick)
stop_ticking = app.add_timer(timer)

stop_ticking()
```

You can call `app.add_timer` while the bot runs, for example in a command. Then the timer starts at once. After it was stopped, you can add it again. To change the interval, stop the timer and add a new one.

A run that is at work when its timer stops is cancelled at its next `await`. This also happens when the bot stops. All timers together get 5 seconds to clean up. Put what must still happen behind `finally`:

```python
@app.every(datetime.timedelta(minutes=5))
async def save() -> None:
    try:
        await asyncio.sleep(1)  # The slow part.
    finally:
        print("Closed the file.")
```

??? question "How do I run it only three times?"

    Count, and let the function stop its own timer:

    ```python
    times: list[str] = []


    async def knock() -> None:
        times.append("knock")
        print(times[-1])
        if len(times) == 3:
            stop_knocking()


    stop_knocking = app.add_timer(
        tasks.Timer(tasks.Every(datetime.timedelta(seconds=10)), knock)
    )
    ```

    Do this in the last line of the function. After it, the function ends at its next `await`.

A timer also works without a bot. Then you start and stop it yourself:

```python title="clock.py"
import asyncio
import datetime

from phobos import tasks


async def tick() -> None:
    print("tick")


async def main() -> None:
    timer = tasks.Timer(tasks.Every(datetime.timedelta(seconds=1)), tick)
    timer.start()
    await asyncio.sleep(3.5)
    timer.stop()
    await timer.wait()


asyncio.run(main())
```

This prints `tick` three times. `wait` returns when the last run has ended.

## A rule of your own

For everything that is neither `every` nor `daily`, write a [`tasks.Schedule`][phobos.tasks.Schedule]. It has one method that answers one question: what is the next moment after `now`? This one runs at every full hour, like a church bell:

```python
class FullHours(tasks.Schedule):
    @override
    def next_after(
        self, now: datetime.datetime, *, last: datetime.datetime
    ) -> datetime.datetime:
        hour = now.replace(minute=0, second=0, microsecond=0)
        return hour + datetime.timedelta(hours=1)


@app.scheduled(FullHours(tasks.Clock()))
async def ring() -> None:
    print("Ding dong")
```

- `now` is the time in UTC, and the answer has to be later than `now`.
- `last` is the moment for which the last run was meant. `every` needs it to stay on its beat.
- `tasks.Clock()` is the clock of this computer. The other one is `tasks.SteadyClock()`: it never jumps when somebody sets the time of the computer. `every` uses the steady one, and `daily` uses the normal one.

## Some things to know

- **Several programs.** If your bot runs in several programs because it has many [shards](sharding.md#several-programs), each of them has all timers. Start them only in one.
- **Limits.** A timer can write a lot. Discord has [limits](../how-it-works/rest.md#why-there-are-limits), and a message every few seconds is annoying long before that.
- **Tests.** The function is still a normal function, so a test can call it. [Testing](testing.md#timers) shows it.

## What goes wrong

### `The interval must be a datetime.timedelta, such as datetime.timedelta(minutes=5), but it is 5.`

`@app.every(5)` does not say if this means seconds or minutes. Write `datetime.timedelta(seconds=5)`.

### `09:00:00 has no time zone, so the timer would move when the bot moves to another computer.`

Add `tzinfo=` to the time, as [above](#every-day-at-nine).

### `ZoneInfoNotFoundError: 'No time zone found with key Europe/Berlin'`

Windows has no list of time zones, and small servers often have none too. Install the package `tzdata`, with `uv add tzdata` or `pip install tzdata`. If you have it, look for a typing mistake in the name.

### `report cannot be a timer. Write it with async def.`

A timer has to be an `async def`, also if there is no `await` in it.

### `report cannot be a timer, because it asks for 'channel', but Phobos passes in nothing.`

Nobody calls a timer with a value. Take what you need from outside of the function, such as `app`, or from `self` in a plugin.

### `NotConnectedError: The bot does not know its own account yet`

The timer has run before the bot was connected, and it uses `app.me`. Take a longer interval. The next run works anyway.

### The timer never runs

- Has one whole interval passed since the start?
- Is `app.run()` the last line of the file? What stands below it is only read after the bot has stopped.
- Is the timer in a plugin? Then look into the log, if the plugin was loaded.
- Does a run wait for ever? Put `asyncio.timeout` around the slow part.

--8<-- "help.md"

## Next

- [Plugins](plugins.md) put timers and commands of one feature together.
- [Shared values](shared-values.md) are the place for a database that everybody uses.
- [Inside Phobos](../how-it-works/phobos-inside.md#from-start-to-end) shows when timers start and stop.
