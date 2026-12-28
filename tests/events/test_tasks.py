"""Timers keep their schedule, on every day of the year."""

import asyncio
from collections.abc import Callable
import contextlib
import datetime
import functools
import itertools
import zoneinfo

import pytest

import fake_discord
from phobos import tasks

MINUTE = datetime.timedelta(minutes=1)
HOUR = datetime.timedelta(hours=1)
DAY = datetime.timedelta(days=1)
START = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)


class FakeClock(tasks.Clock):
    """Jumps to the next moment, so a year takes a second."""

    def __init__(self, now: datetime.datetime = START) -> None:
        self.time = now
        self.naps: list[float] = []
        self.change = datetime.timedelta()
        """What someone adds to the clock after the first nap."""

    def now(self) -> datetime.datetime:
        return self.time

    async def sleep(self, seconds: float) -> None:
        self.naps.append(seconds)
        self.time += datetime.timedelta(seconds=seconds) + self.change
        self.change = datetime.timedelta()
        await asyncio.sleep(0)


class Diary:
    """Notes when its timer ran, and can take some time for it."""

    def __init__(self, clock: FakeClock, *lengths: datetime.timedelta) -> None:
        self.clock = clock
        self.lengths = iter(lengths)
        self.runs: list[datetime.datetime] = []

    async def write(self) -> None:
        self.runs.append(self.clock.time)
        self.clock.time += next(self.lengths, datetime.timedelta())


@contextlib.asynccontextmanager
async def running(timer: tasks.Timer):
    """Stops the timer at the end, whatever happens."""
    timer.start()
    try:
        async with asyncio.timeout(10):
            yield timer
    finally:
        timer.stop()
        async with asyncio.timeout(5):
            await timer.wait()


async def collect(
    schedule: tasks.Schedule, diary: Diary, count: int
) -> list[datetime.datetime]:
    """Runs a timer until it has written so many entries."""
    async with running(tasks.Timer(schedule, diary.write)):
        await fake_discord.until(lambda: len(diary.runs) >= count, seconds=10)
    return diary.runs[:count]


def minutes(*numbers: float) -> list[datetime.datetime]:
    return [START + number * MINUTE for number in numbers]


# Every


async def test_every_waits_first_and_keeps_its_steps():
    clock = FakeClock()

    runs = await collect(tasks.Every(MINUTE, clock=clock), Diary(clock), 3)

    assert runs == minutes(1, 2, 3)


async def test_every_does_not_drift():
    clock = FakeClock()
    schedule = tasks.Every(MINUTE, clock=clock)
    diary = Diary(clock, *itertools.repeat(0.3 * MINUTE, 5_000))

    runs = await collect(schedule, diary, 5_000)

    assert runs[-1] == START + 5_000 * MINUTE


async def test_a_run_that_takes_too_long_skips_what_it_missed():
    clock = FakeClock()
    schedule = tasks.Every(MINUTE, clock=clock)
    diary = Diary(clock, 2.5 * MINUTE, MINUTE)

    runs = await collect(schedule, diary, 4)

    # The first one ends at 3.5. The second one ends exactly at 5, when
    # the next one is due already.
    assert runs == minutes(1, 4, 6, 7)


async def test_two_runs_of_one_timer_never_overlap():
    at_work = most = count = 0

    async def slow() -> None:
        nonlocal at_work, most, count
        at_work += 1
        most = max(most, at_work)
        await asyncio.sleep(0.01)
        at_work -= 1
        count += 1

    short = tasks.Every(datetime.timedelta(milliseconds=1))
    async with running(tasks.Timer(short, slow)):
        await fake_discord.until(lambda: count >= 5)

    assert most == 1


async def test_a_tiny_interval_leaves_room_for_others():
    count = 0

    async def quick() -> None:
        nonlocal count
        count += 1

    tiny = tasks.Every(datetime.timedelta(microseconds=1))
    async with running(tasks.Timer(tiny, quick)):
        await fake_discord.until(lambda: count >= 100)


async def test_a_huge_interval_waits():
    timer = tasks.Timer(tasks.Every(36_525 * DAY), Diary(FakeClock()).write)
    async with running(timer):
        await asyncio.sleep(0)

        assert timer.is_running


@pytest.mark.parametrize(
    "interval", [datetime.timedelta(), -MINUTE, datetime.timedelta.max]
)
def test_an_impossible_interval_raises_at_once(interval):
    with pytest.raises(ValueError, match="longer than zero"):
        tasks.every(interval)


async def tick() -> None: ...


@pytest.mark.parametrize("wrong", [5, tick], ids=["number", "no brackets"])
def test_a_wrong_time_says_what_to_write(wrong):
    with pytest.raises(ValueError, match=r"timedelta\(minutes=5\), but it"):
        tasks.every(wrong)
    with pytest.raises(ValueError, match=r"datetime\.time\(9, .*, but it"):
        tasks.daily(wrong)


def test_the_steady_clock_follows_the_real_one_and_never_goes_back():
    clock = tasks.SteadyClock()
    readings = [clock.now() for _ in range(1_000)]

    assert readings == sorted(readings)
    real = datetime.datetime.now(datetime.UTC)
    assert abs(real - clock.now()) < datetime.timedelta(seconds=5)
    assert isinstance(tasks.Every(MINUTE).clock, tasks.SteadyClock)


def test_nobody_can_set_the_steady_clock(monkeypatch):
    monkeypatch.setattr(tasks.Clock, "now", lambda _: START)
    clock = tasks.SteadyClock()
    monkeypatch.setattr(tasks.Clock, "now", lambda _: START - DAY)

    assert START <= clock.now() < START + MINUTE


# Daily


def zone(name: str) -> zoneinfo.ZoneInfo:
    return zoneinfo.ZoneInfo(name)


def moments(
    schedule: tasks.Schedule, since: datetime.datetime, count: int
) -> list[datetime.datetime]:
    """Asks a schedule for one moment after another."""
    found = [since.astimezone(datetime.UTC)]
    for _ in range(count):
        found.append(schedule.next_after(found[-1], last=found[-1]))
    return found[1:]


def test_daily_refuses_a_time_without_a_time_zone():
    with pytest.raises(ValueError, match=r"09:00:00 has no time zone.*tzinfo"):
        tasks.daily(datetime.time(9))


@pytest.mark.parametrize(
    "place",
    [
        "Europe/Berlin",
        "America/New_York",
        "Asia/Baghdad",
        "Australia/Lord_Howe",  # Its clocks change by half an hour.
        "Africa/Cairo",  # Its clocks change at midnight.
        "America/Nuuk",  # Its clocks change before midnight.
    ],
)
@pytest.mark.parametrize(
    "clock_time", ["00:00", "00:30", "02:00", "02:30", "03:00", "09:00"]
)
def test_daily_runs_once_on_each_day_of_ten_years(place, clock_time):
    time = datetime.time.fromisoformat(clock_time).replace(tzinfo=zone(place))
    first = datetime.datetime(2020, 1, 1, 12, tzinfo=zone(place))

    found = moments(tasks.Daily(time), first, 3_653)

    local = [moment.astimezone(zone(place)) for moment in found]
    days = [moment.date() for moment in local]
    assert days == [first.date() + n * DAY for n in range(1, 3_654)]
    moved = [moment for moment in local if moment.time() != time.replace()]
    # Only where the time is missing, the run comes later on that day.
    for moment in moved:
        gap = moment.replace(tzinfo=None) - datetime.datetime.combine(
            moment.date(), time.replace(tzinfo=None)
        )
        assert datetime.timedelta(0) < gap <= HOUR
    assert len(moved) <= 10


def test_a_time_in_the_missing_hour_runs_an_hour_later():
    schedule = tasks.Daily(datetime.time(2, 30, tzinfo=zone("Europe/Berlin")))
    since = datetime.datetime(2026, 3, 28, 12, tzinfo=datetime.UTC)

    found = moments(schedule, since, 2)

    # 02:30 does not exist on 29 March. There, the clocks show 03:30.
    assert found == [
        datetime.datetime(2026, 3, 29, 1, 30, tzinfo=datetime.UTC),
        datetime.datetime(2026, 3, 30, 0, 30, tzinfo=datetime.UTC),
    ]


def test_a_time_in_the_double_hour_runs_only_the_first_time():
    schedule = tasks.Daily(
        datetime.time(1, 30, tzinfo=zone("America/New_York"))
    )
    since = datetime.datetime(2026, 10, 31, 12, tzinfo=datetime.UTC)

    found = moments(schedule, since, 2)

    assert found == [
        datetime.datetime(2026, 11, 1, 5, 30, tzinfo=datetime.UTC),
        datetime.datetime(2026, 11, 2, 6, 30, tzinfo=datetime.UTC),
    ]


@pytest.mark.parametrize("day", [(2026, 3, 29), (2026, 10, 25)])
def test_the_second_half_of_a_double_hour_cannot_be_chosen(day):
    # Python marks it with `fold`, but `daily` has a rule of its own.
    time = datetime.time(2, 30, tzinfo=zone("Europe/Berlin"))
    midnight = datetime.datetime(*day, tzinfo=time.tzinfo)

    assert moments(tasks.Daily(time.replace(fold=1)), midnight, 2) == moments(
        tasks.Daily(time), midnight, 2
    )


def test_a_time_that_moved_past_midnight_is_not_lost():
    # On 4 May 2018, the clocks went from 23:30 to 00:00.
    place = zone("Asia/Pyongyang")
    schedule = tasks.Daily(datetime.time(23, 45, tzinfo=place))
    now = datetime.datetime(2018, 5, 5, 0, 5, tzinfo=place)

    (found,) = moments(schedule, now, 1)

    assert found.astimezone(place) == datetime.datetime(
        2018, 5, 5, 0, 15, tzinfo=place
    )


def test_a_time_that_is_over_before_its_day_comes_the_day_after():
    # On 5 March 2010, the clocks went from 02:00 back to 23:00.
    place = zone("Antarctica/Casey")
    schedule = tasks.Daily(datetime.time(0, 59, tzinfo=place))
    now = datetime.datetime(2010, 3, 4, 15, tzinfo=datetime.UTC)

    (found,) = moments(schedule, now, 1)

    assert found.astimezone(place) == datetime.datetime(
        2010, 3, 6, 0, 59, tzinfo=place
    )


def test_daily_understands_a_fixed_offset():
    offset = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    schedule = tasks.Daily(datetime.time(9, tzinfo=offset))

    assert moments(schedule, START, 1) == [
        datetime.datetime(2026, 1, 1, 3, 30, tzinfo=datetime.UTC)
    ]


async def test_a_daily_timer_runs_through_the_days_that_change():
    clock = FakeClock(datetime.datetime(2026, 3, 27, tzinfo=datetime.UTC))
    time = datetime.time(9, tzinfo=zone("Europe/Berlin"))

    runs = await collect(tasks.Daily(time, clock=clock), Diary(clock), 4)

    assert [run.hour for run in runs] == [8, 8, 7, 7]
    assert [run.day for run in runs] == [27, 28, 29, 30]
    assert max(clock.naps) <= 60  # It looks at the clock again and again.


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (5 * HOUR, START + 9 * HOUR),
        (-30 * DAY, START - 30 * DAY + 9 * HOUR),
        # What was jumped over comes at once, and only one time.
        (3 * DAY + 12 * HOUR, START + 3 * DAY + 12 * HOUR + MINUTE),
    ],
)
async def test_daily_follows_a_clock_that_someone_sets(change, expected):
    clock = FakeClock()
    clock.change = change
    time = datetime.time(9, tzinfo=datetime.UTC)

    first, second = await collect(
        tasks.Daily(time, clock=clock), Diary(clock), 2
    )

    assert first == expected
    assert first < second <= first + DAY
    assert second.time() == datetime.time(9)


def test_daily_does_not_run_twice_when_the_clock_goes_back():
    schedule = tasks.Daily(datetime.time(9, tzinfo=datetime.UTC))
    nine = START + 9 * HOUR

    # The run was at nine. After it, the clock shows a bit less again.
    found = schedule.next_after(nine - MINUTE, last=nine)

    assert found == nine + DAY


def test_daily_forgets_a_run_that_happened_with_a_wrong_clock():
    schedule = tasks.Daily(datetime.time(9, tzinfo=datetime.UTC))

    found = schedule.next_after(START, last=START + 400 * DAY)

    assert found == START + 9 * HOUR


# Errors


async def test_a_timer_keeps_its_schedule_after_an_error(caplog):
    clock = FakeClock()
    diary = Diary(clock)

    async def refresh() -> None:
        await diary.write()
        if len(diary.runs) < 3:
            raise ZeroDivisionError("private")

    async with running(tasks.Timer(tasks.Every(MINUTE, clock=clock), refresh)):
        await fake_discord.until(lambda: len(diary.runs) >= 4)

    assert diary.runs[:4] == minutes(1, 2, 3, 4)
    (first, second) = caplog.records
    assert "refresh" in first.getMessage()
    assert first.exc_info is not None
    assert first.exc_info[0] is second.exc_info[0] is ZeroDivisionError


async def test_a_cancel_from_inside_is_an_error_like_others(caplog):
    clock = FakeClock()
    diary = Diary(clock)

    async def refresh() -> None:
        await diary.write()
        raise asyncio.CancelledError  # Another task was cancelled.

    async with running(tasks.Timer(tasks.Every(MINUTE, clock=clock), refresh)):
        await fake_discord.until(lambda: len(diary.runs) >= 2)

    assert "refresh" in caplog.text


async def test_an_error_in_a_schedule_ends_the_timer_and_is_logged(caplog):
    class Once(tasks.Every):
        """A rule of someone's own, with a mistake."""

        def next_after(self, now, *, last):
            if last > START:
                raise ZeroDivisionError
            return super().next_after(now, last=last)

    clock = FakeClock()
    diary = Diary(clock)
    timer = tasks.Timer(Once(MINUTE, clock=clock), diary.write)
    timer.start()
    async with asyncio.timeout(5):
        await timer.wait()

    assert diary.runs == minutes(1)
    assert not timer.is_running
    (record,) = caplog.records
    assert "Diary.write has ended" in record.getMessage()
    assert record.exc_info is not None
    assert record.exc_info[0] is ZeroDivisionError


# Starting and stopping


async def nothing() -> None:
    """Does nothing."""


def soon(function: Callable) -> tasks.Timer:
    return tasks.Timer(
        tasks.Every(datetime.timedelta(milliseconds=1)), function
    )


async def test_a_timer_stops_before_its_first_run():
    timer = soon(nothing)
    assert not timer.is_running
    timer.stop()  # Nothing happens, because it never started.
    await timer.wait()

    timer.start()
    assert timer.is_running
    timer.stop()
    async with asyncio.timeout(5):
        await timer.wait()

    assert not timer.is_running


async def test_stopping_cancels_a_run_and_waits_for_its_end():
    steps = []

    async def slow() -> None:
        steps.append("start")
        try:
            await asyncio.sleep(60)
        finally:
            steps.append("closing")
            await asyncio.sleep(0.01)
            steps.append("closed")

    timer = soon(slow)
    timer.start()
    await fake_discord.until(lambda: steps)
    timer.stop()
    await fake_discord.until(lambda: "closing" in steps)
    timer.stop()  # Nothing of this may disturb the first one.
    timer.start()
    timer.stop()
    async with asyncio.timeout(5):
        await timer.wait()

    assert steps == ["start", "closing", "closed"]


async def test_an_abort_ends_a_run_that_hangs_while_it_cleans_up():
    steps = []

    async def hangs() -> None:
        steps.append("start")
        try:
            await asyncio.sleep(60)
        finally:
            steps.append("closing")
            await asyncio.sleep(60)

    timer = soon(hangs)
    timer.abort()  # Nothing happens, because it never started.
    timer.start()
    await fake_discord.until(lambda: steps)
    timer.stop()
    await fake_discord.until(lambda: "closing" in steps)
    timer.abort()
    async with asyncio.timeout(5):
        await timer.wait()

    assert steps == ["start", "closing"]


@pytest.mark.parametrize("way", ["timeout", "group"])
async def test_a_stop_counts_while_a_run_cancels_itself(way):
    # A timeout and a `TaskGroup` end their block with a cancel of
    # their own. It must not hide the one from `stop`.
    is_closing = asyncio.Event()
    count = 0

    async def slow() -> None:
        try:
            await asyncio.sleep(60)
        finally:
            is_closing.set()
            await asyncio.sleep(0.01)

    async def fail() -> None:
        raise ZeroDivisionError

    async def refresh() -> None:
        nonlocal count
        count += 1
        if way == "timeout":
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(0):
                    await slow()
            await asyncio.sleep(60)
        else:
            async with asyncio.TaskGroup() as group:
                group.create_task(fail())
                await slow()

    timer = soon(refresh)
    timer.start()
    await is_closing.wait()
    assert timer.is_running
    timer.stop()
    assert not timer.is_running
    async with asyncio.timeout(5):
        await timer.wait()

    assert count == 1


async def test_a_run_that_swallows_its_cancel_still_ends_the_timer(caplog):
    count = 0

    async def stubborn() -> None:
        nonlocal count
        count += 1
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.sleep(60)

    timer = soon(stubborn)
    timer.start()
    await fake_discord.until(lambda: count)
    timer.stop()
    async with asyncio.timeout(5):
        await timer.wait()

    assert count == 1
    assert not caplog.records


async def test_a_run_that_fails_while_it_is_stopped_is_logged(caplog):
    is_at_work = asyncio.Event()

    async def careless() -> None:
        is_at_work.set()
        try:
            await asyncio.sleep(60)
        finally:
            raise ZeroDivisionError

    timer = soon(careless)
    timer.start()
    await is_at_work.wait()
    timer.stop()
    async with asyncio.timeout(5):
        await timer.wait()

    assert "careless" in caplog.text
    assert not timer.is_running


@pytest.mark.parametrize("waits", [True, False])
async def test_a_timer_can_stop_itself(waits, caplog):
    count = 0

    async def once() -> None:
        nonlocal count
        count += 1
        timer.stop()
        if waits:
            await timer.wait()  # This must not wait for itself.

    timer = soon(once)
    timer.start()
    async with asyncio.timeout(5):
        await timer.wait()

    assert count == 1
    assert not caplog.records


async def test_a_run_does_not_wait_for_itself():
    async def odd() -> None:
        await timer.wait()
        timer.stop()

    timer = soon(odd)
    timer.start()
    async with asyncio.timeout(5):
        await timer.wait()


async def test_starting_twice_runs_one_timer():
    clock = FakeClock()
    diary = Diary(clock)
    timer = tasks.Timer(tasks.Every(MINUTE, clock=clock), diary.write)
    timer.start()
    async with running(timer):
        names = [task.get_name() for task in asyncio.all_tasks()]
        assert names.count(timer.name) == 1
        await fake_discord.until(lambda: len(diary.runs) >= 3)

    assert diary.runs[:3] == minutes(1, 2, 3)


async def test_a_new_start_waits_for_the_old_run_to_end():
    at_work = most = count = 0

    async def slow() -> None:
        nonlocal at_work, most, count
        at_work += 1
        most = max(most, at_work)
        count += 1
        try:
            await asyncio.sleep(0.001)
        finally:
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.sleep(0.02)
            at_work -= 1

    timer = soon(slow)
    timer.start()
    await fake_discord.until(lambda: count)
    timer.stop()
    before = count
    async with running(timer):
        assert timer.is_running
        await fake_discord.until(lambda: count > before)

    assert most == 1


async def test_waiting_covers_every_run_that_still_ends():
    is_at_work, may_end = asyncio.Event(), asyncio.Event()

    async def slow() -> None:
        is_at_work.set()
        while not may_end.is_set():
            with contextlib.suppress(asyncio.CancelledError):
                await may_end.wait()

    timer = soon(slow)
    timer.start()
    await is_at_work.wait()
    timer.stop()
    timer.start()
    timer.stop()
    waiting = asyncio.create_task(timer.wait())
    await asyncio.wait([waiting], timeout=0.05)
    assert not waiting.done()

    may_end.set()
    async with asyncio.timeout(5):
        await waiting


async def test_waiting_covers_a_run_that_starts_later():
    is_closed = False

    async def slow() -> None:
        nonlocal is_closed
        is_at_work.set()
        try:
            await asyncio.sleep(60)
        finally:
            await asyncio.sleep(0.01)
            is_closed = True

    is_at_work = asyncio.Event()
    timer = soon(slow)
    timer.start()
    waiting = asyncio.create_task(timer.wait())
    await is_at_work.wait()
    timer.stop()
    async with asyncio.timeout(5):
        await waiting

    assert is_closed


async def test_a_cancel_while_waiting_is_not_lost():
    timer = soon(nothing)
    async with running(timer):
        waiting = asyncio.create_task(timer.wait())
        await asyncio.sleep(0)
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting

        assert timer.is_running


async def test_the_end_of_the_program_ends_a_timer(caplog):
    async def program() -> None:
        soon(functools.partial(asyncio.sleep, 60)).start()
        await asyncio.sleep(0.01)

    await asyncio.to_thread(asyncio.run, program())

    assert not caplog.records


async def test_stopping_at_the_end_of_the_program_lets_a_run_clean_up():
    steps = []

    async def slow() -> None:
        steps.append("start")
        try:
            await asyncio.sleep(60)
        finally:
            steps.append("closing")
            await asyncio.sleep(0.02)
            steps.append("closed")

    async def own(timer: tasks.Timer) -> None:
        timer.start()
        try:
            await asyncio.sleep(60)
        finally:
            await fake_discord.until(lambda: "closing" in steps)
            timer.stop()
            await timer.wait()

    async def program() -> None:
        owner = asyncio.create_task(own(soon(slow)))
        await fake_discord.until(lambda: steps)
        assert not owner.done()

    # `asyncio.run` cancels the owner and the run. Then the owner stops
    # the timer, and a second cancel would cut off the run.
    await asyncio.to_thread(asyncio.run, program())

    assert steps == ["start", "closing", "closed"]


# Marks


class Reports:
    """Has timers, like a plugin."""

    def __init__(self) -> None:
        self.count = 0

    @tasks.every(MINUTE)
    async def remind(self) -> None:
        self.count += 1

    @tasks.daily(datetime.time(9, tzinfo=datetime.UTC))
    async def good_morning(self) -> None:
        self.count += 100

    async def other(self) -> None:
        """Has no mark."""


@tasks.every(MINUTE)
@tasks.every(HOUR)
async def tidy() -> None:
    """Has two schedules."""


async def test_marked_methods_stay_ordinary_methods():
    reports = Reports()
    await reports.remind()

    assert reports.count == 1


async def test_an_object_gives_a_timer_for_each_mark():
    reports = Reports()

    remind, morning = tasks.find_timers(reports)

    assert remind.name == "Reports.remind"
    assert isinstance(remind.schedule, tasks.Every)
    assert remind.schedule.interval == MINUTE
    assert isinstance(morning.schedule, tasks.Daily)
    assert morning.schedule.time == datetime.time(9, tzinfo=datetime.UTC)
    assert not remind.is_running


async def test_a_found_timer_calls_its_own_object():
    class Quick:
        def __init__(self) -> None:
            self.count = 0

        @tasks.every(datetime.timedelta(milliseconds=1))
        async def run(self) -> None:
            self.count += 1

    first, second = Quick(), Quick()
    (timer,) = tasks.find_timers(first)
    async with running(timer):
        await fake_discord.until(lambda: first.count >= 2)

    assert second.count == 0


def test_a_marked_function_gives_its_timers():
    hourly, minutely = tasks.find_timers(tidy)

    assert hourly.name == minutely.name == "tidy"
    assert isinstance(hourly.schedule, tasks.Every)
    assert hourly.schedule.interval == HOUR
    assert len(tasks.find_timers(Reports().remind)) == 1


@pytest.mark.parametrize("owner", [tidy, Reports()], ids=["function", "class"])
def test_a_tool_can_make_the_timers_itself(owner):
    def make(schedule, function):
        return tasks.Timer(schedule, function, name="mine")

    made = tasks.find_timers(owner, make=make)

    assert [timer.name for timer in made] == ["mine", "mine"]


def test_a_subclass_can_replace_and_keep_timers():
    class Louder(Reports):
        async def remind(self) -> None:
            self.count += 10

        @tasks.every(HOUR)
        async def good_morning(self) -> None:
            self.count += 1000

        @tasks.every(HOUR)
        async def extra(self) -> None:
            """Is new."""

    remind, morning, extra = tasks.find_timers(Louder())

    assert remind.name.endswith("Louder.remind")
    assert remind.schedule.interval == MINUTE
    assert isinstance(morning.schedule, tasks.Every)
    assert extra.name == "Louder.extra"


def test_an_object_without_marks_gives_nothing():
    assert tasks.find_timers(object()) == []
    assert tasks.find_timers(nothing) == []


def test_an_object_that_answers_to_every_name_works():
    class Proxy(Reports):
        """Hands unknown names to something else."""

        def __getattr__(self, name: str) -> Callable:
            return print

    assert len(tasks.find_timers(Proxy())) == 2


def test_a_class_instead_of_an_object_raises():
    with pytest.raises(ValueError, match=r"Reports is a class.*Reports\(\)"):
        tasks.find_timers(Reports)


# Mistakes


def test_a_function_without_async_raises_at_once():
    def plain() -> None:
        """Forgot the async."""

    with pytest.raises(ValueError, match=r"plain.*async def"):
        tasks.every(MINUTE)(plain)
    with pytest.raises(ValueError, match=r"plain.*async def"):
        soon(plain)


def test_a_function_that_wants_something_raises_at_once():
    async def greet(name) -> None:
        """Nobody can fill in the name."""

    with pytest.raises(ValueError, match=r"greet.*'name'.*\.py, line \d+"):
        soon(greet)
    with pytest.raises(ValueError, match=r"remind.*'self'"):
        soon(Reports.remind)
    soon(functools.partial(greet, "ada"))


def test_a_timer_can_have_a_name():
    timer = tasks.Timer(tasks.Every(MINUTE), nothing, name="backup")

    assert timer.name == "backup"
    assert "sleep" in soon(functools.partial(asyncio.sleep, 1)).name
