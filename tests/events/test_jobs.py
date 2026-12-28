"""A job runs once, beside everything else, and never dies in silence."""

import asyncio
import contextvars
import datetime
import gc
import warnings

import pytest

import fake_discord
from phobos import tasks


@pytest.fixture(autouse=True)
def no_warnings():
    """Fails when Python says that nobody waited for a coroutine."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        yield
        gc.collect()
    assert [str(each.message) for each in caught] == []


async def test_a_job_gives_its_answer_and_has_a_name() -> None:
    async def count() -> int:
        return 5

    job = tasks.start_job(count())

    assert "count" in job.get_name()
    assert await job == 5
    assert tasks.start_job(count(), name="counter").get_name() == "counter"


def in_jumps(program) -> None:
    """Runs a program whose clock jumps to the next thing to do."""
    with asyncio.Runner(loop_factory=fake_discord.JumpingLoop) as runner:
        runner.run(program())


@pytest.mark.parametrize(
    ("after", "seconds"),
    [(90, 90), (0, 0), (datetime.timedelta(minutes=2), 120), (0.5, 0.5)],
)
def test_a_job_can_start_later(after, seconds) -> None:
    async def program() -> None:
        loop = asyncio.get_running_loop()
        start = loop.time()

        async def look() -> float:
            return loop.time() - start

        job = tasks.start_job(look(), after=after)
        assert await job == pytest.approx(seconds, abs=0.1)
        assert "look" in job.get_name()

    in_jumps(program)


@pytest.mark.parametrize("settle", [0, 3])
async def test_a_job_that_never_starts_leaves_nothing(settle, caplog) -> None:
    ran = []

    async def work() -> None:
        ran.append(1)

    job = tasks.start_job(work(), after=1000)
    for _ in range(settle):
        await asyncio.sleep(0)
    await tasks.end_job(job, patience=1)
    del job

    assert not ran
    assert caplog.records == []


@pytest.mark.parametrize(
    "after",
    [-1, float("nan"), float("inf"), "5", datetime.timedelta(seconds=-1)],
)
async def test_an_impossible_time_raises_at_once(after) -> None:
    async def work() -> None: ...

    with pytest.raises(ValueError, match=r"after= must be a .*, but it is"):
        tasks.start_job(work(), after=after)


async def test_the_error_keeps_what_somebody_entered_for_itself() -> None:
    async def work() -> None: ...

    with pytest.raises(ValueError, match="it is str") as caught:
        tasks.start_job(work(), after="a private text")

    assert "private" not in str(caught.value)


async def test_a_function_without_brackets_says_what_to_write() -> None:
    async def work() -> None: ...

    with pytest.raises(ValueError, match=r"work is no coroutine.*brackets"):
        tasks.start_job(work)


def test_without_a_loop_no_job_can_start() -> None:
    async def work() -> None: ...

    with pytest.raises(RuntimeError, match="no running event loop"):
        tasks.start_job(work())


async def test_a_job_that_may_not_start_leaves_nothing() -> None:
    def refuse() -> None:
        raise LookupError("It is closed.")

    async def work() -> None: ...

    with pytest.raises(LookupError, match="It is closed"):
        tasks.start_job(work(), check=refuse)
    await tasks.start_job(work(), check=lambda: None)


@pytest.mark.parametrize("after", [None, 0])
async def test_an_error_goes_to_the_log_also_if_somebody_holds_the_job(
    after, caplog
) -> None:
    async def breaks() -> None:
        raise LookupError("no signal")

    job = tasks.start_job(breaks(), name="the radio", after=after)
    await asyncio.wait([job])
    await asyncio.sleep(0)

    [line] = caplog.records
    assert line.getMessage() == "The job the radio failed"
    assert "no signal" in caplog.text


async def test_a_job_sees_the_context_variables_that_you_choose() -> None:
    color = contextvars.ContextVar("color", default="none")
    context = contextvars.copy_context()
    context.run(color.set, "red")

    async def look() -> str:
        return color.get()

    assert await tasks.start_job(look(), context=context) == "red"
    assert await tasks.start_job(look(), context=context, after=0) == "red"
    assert await tasks.start_job(look()) == "none"


async def test_a_job_that_ends_in_time_is_cancelled_only_once(caplog) -> None:
    async def work() -> None:
        await asyncio.sleep(60)

    job = tasks.start_job(work())
    await asyncio.sleep(0)
    await tasks.end_job(job, patience=0.02)
    # The second cancel would come now, and say so.
    await asyncio.sleep(0.05)

    assert job.cancelled()
    assert not caplog.records
