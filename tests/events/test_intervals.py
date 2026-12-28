"""An interval can be written in words, and can start at once."""

import asyncio
from collections.abc import Callable
import datetime
import inspect
from typing import override

import pytest

from events import test_tasks
from phobos import plugins
from phobos import tasks

MINUTE = datetime.timedelta(minutes=1)


def find_interval(timer: tasks.Timer) -> datetime.timedelta:
    schedule = timer.schedule
    assert isinstance(schedule, tasks.Every)
    return schedule.interval


@pytest.mark.parametrize(
    ("words", "seconds"),
    [
        ({"seconds": 5}, 5),
        ({"minutes": 5}, 300),
        ({"hours": 1, "minutes": 30}, 5_400),
        ({"days": 1}, 86_400),
        ({"seconds": 0.5}, 0.5),
    ],
)
def test_words_make_the_same_interval_as_an_object(words, seconds) -> None:
    assert tasks.Every(**words).interval == datetime.timedelta(seconds=seconds)


class Collector(plugins.Plugin):
    """Keeps its timers where a test can see them."""

    def __init__(self) -> None:
        super().__init__("clean")
        self.timers: list[tasks.Timer] = []

    @override
    def add_timer(self, timer: tasks.Timer) -> Callable[[], None]:
        self.timers.append(timer)
        return super().add_timer(timer)


def test_every_style_takes_the_words() -> None:
    plugin = Collector()

    @plugin.every(minutes=5, now=True)
    async def by_plugin() -> None: ...

    @tasks.every(minutes=5, now=True)
    async def by_mark() -> None: ...

    class Cleaner:
        @tasks.every(minutes=5, now=True)
        async def clean(self) -> None: ...

    timers = [
        *plugin.timers,
        *tasks.find_timers(by_mark),
        *tasks.find_timers(Cleaner()),
    ]
    assert [find_interval(timer) for timer in timers] == [5 * MINUTE] * 3
    assert all(timer.schedule.starts_at_once for timer in timers)


def test_all_words_can_be_written_in_the_decorators() -> None:
    words = set(tasks.EverySettings.__annotations__)
    known = set(inspect.signature(tasks.Every).parameters)

    assert known - words == {"interval", "clock"}


@pytest.mark.parametrize(
    ("words", "text"),
    [
        ({}, "Write how often this runs, such as minutes=5"),
        ({"minutes": 0}, "longer than zero"),
        ({"minutes": -5}, "longer than zero"),
        ({"days": 1_000_000}, "at most 100 years"),
        ({"minutes": "5"}, "made of numbers"),
        ({"minutes": float("nan")}, "made of numbers"),
        ({"minutes": float("inf")}, "made of numbers"),
        ({"interval": MINUTE, "seconds": 5}, "in one way: .* or seconds"),
    ],
)
def test_a_wrong_interval_raises_at_once(words, text) -> None:
    with pytest.raises(ValueError, match=text):
        tasks.every(**words)


def test_a_wrong_word_raises_at_once() -> None:
    with pytest.raises(TypeError, match="minute"):
        tasks.every(minute=5)


async def test_now_runs_at_once_and_then_after_each_interval() -> None:
    clock = test_tasks.FakeClock()
    schedule = tasks.Every(minutes=1, now=True, clock=clock)
    diary = test_tasks.Diary(clock, 0.5 * MINUTE)

    runs = await test_tasks.collect(schedule, diary, 4)

    # The long first run does not move the others.
    assert runs == test_tasks.minutes(0, 1, 2, 3)


async def test_without_now_the_first_run_comes_later() -> None:
    clock = test_tasks.FakeClock()
    schedule = tasks.Every(minutes=1, clock=clock)

    runs = await test_tasks.collect(schedule, test_tasks.Diary(clock), 2)

    assert runs == test_tasks.minutes(1, 2)


async def test_a_schedule_of_your_own_can_start_at_once() -> None:
    class Never(tasks.Schedule):
        """Only the start counts."""

        starts_at_once = True

        def __init__(self) -> None:
            self.clock = tasks.SteadyClock()

        def next_after(self, now, *, last):
            return now + MINUTE

    ran = asyncio.Event()

    async def greet() -> None:
        ran.set()

    async with (
        asyncio.timeout(5),
        test_tasks.running(tasks.Timer(Never(), greet)),
    ):
        await ran.wait()
