"""The questions for members go out one by one, and none is lost."""

import asyncio

import pytest

import fake_discord
from phobos import cache
from phobos import errors
from phobos import events
from phobos import listeners
from phobos import models
from phobos.bot import jobs as jobs_lib
from phobos.bot import people


def in_jumps(program) -> None:
    """Runs a program whose clock jumps to the next thing to do."""
    with asyncio.Runner(loop_factory=fake_discord.JumpingLoop) as runner:
        runner.run(program())


class Line:
    """A gateway that writes down each question, and when it came."""

    def __init__(self) -> None:
        self.is_connected = True
        self.error: Exception | None = None
        self.asked: list[tuple[int, int]] = []
        self.nonces: list[str | None] = []
        self._start = asyncio.get_running_loop().time()

    @property
    def servers(self) -> list[int]:
        return [guild_id for _, guild_id in self.asked]

    @property
    def now(self) -> int:
        return round(asyncio.get_running_loop().time() - self._start)

    async def request_guild_members(
        self, guild_id: int, *, nonce: str | None = None
    ) -> None:
        if self.error is not None:
            raise self.error
        self.asked.append((self.now, guild_id))
        self.nonces.append(nonce)


class Stage:
    """A cache and what fills it, without a bot."""

    def __init__(self, jobs: jobs_lib.Jobs, *, shards: int = 1) -> None:
        self.lines = [Line() for _ in range(shards)]
        self.line = self.lines[0]
        self.memory = cache.Cache(members=True)
        self.dispatcher = listeners.Dispatcher()
        self.dispatcher.add_listener(self.memory)
        self.loader = people.MemberLoader(
            lambda guild_id: self.lines[guild_id % shards], self.memory, jobs
        )

    def hear(self, event: events.Event) -> None:
        self.dispatcher.dispatch(event)
        self.loader.look(event)

    def come(self, *numbers: int) -> None:
        for number in numbers:
            self.hear(events.GuildCreate(id=models.Snowflake(number)))

    def answer(
        self, nonce: str | None, index: int = 0, count: int = 1
    ) -> None:
        self.hear(
            events.GuildMembersChunk(
                guild_id=models.Snowflake(1),
                chunk_index=index,
                chunk_count=count,
                nonce=nonce,
            )
        )

    def refuse(self, nonce: str | None, seconds: float) -> None:
        self.hear(
            events.RateLimited(
                opcode=8,
                retry_after=seconds,
                metadata=models.RateLimitMetadata(
                    guild_id=models.Snowflake(1), nonce=nonce
                ),
            )
        )


def test_a_question_that_came_too_early_comes_again(caplog) -> None:
    # A bot that starts twice within 30 seconds has this every time.
    async def program() -> None:
        async with jobs_lib.Jobs() as jobs:
            stage = Stage(jobs)
            stage.come(1, 2)
            await asyncio.sleep(1)
            stage.refuse("of somebody else", 1)
            stage.hear(events.RateLimited(opcode=8, retry_after=1))
            stage.refuse(stage.line.nonces[-1], 20)
            await asyncio.sleep(25)
            assert stage.line.asked == [(0, 1), (21, 1)]
            stage.answer(stage.line.nonces[-1])
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            assert stage.line.asked[2:] == [(26, 2)]

    in_jumps(program)
    assert not caplog.records


def test_it_waits_for_the_last_part_of_its_own_answer() -> None:
    async def program() -> None:
        async with jobs_lib.Jobs() as jobs:
            stage = Stage(jobs)
            stage.come(1, 2)
            await asyncio.sleep(1)
            nonce = stage.line.nonces[0]
            stage.answer(None)
            stage.answer("a question of yours")
            for index in range(3):
                # Each part gets the full time, because many can come.
                await asyncio.sleep(people._PATIENCE - 5)
                assert len(stage.line.asked) == 1
                stage.answer(nonce, index, 3)
            await asyncio.sleep(1)
            assert [each for _, each in stage.line.asked] == [1, 2]

    in_jumps(program)


def test_a_server_that_never_answers_is_a_warning(caplog) -> None:
    async def program() -> None:
        async with jobs_lib.Jobs() as jobs:
            stage = Stage(jobs)
            stage.come(1, 2)
            await asyncio.sleep(people._PATIENCE * 3 + 1)
            assert [each for _, each in stage.line.asked] == [1, 1, 1, 2]

    in_jumps(program)
    (record,) = caplog.records
    assert "does not know everybody in the server 1" in record.getMessage()


def test_without_a_connection_the_question_only_waits() -> None:
    async def program() -> None:
        async with jobs_lib.Jobs() as jobs:
            stage = Stage(jobs)
            stage.line.is_connected = False
            stage.come(1)
            await asyncio.sleep(people._PATIENCE * 10 - 5)
            assert len(stage.line.asked) == 1
            stage.line.is_connected = True
            await asyncio.sleep(people._PATIENCE)
            assert len(stage.line.asked) == 2

    in_jumps(program)


def test_a_server_that_went_away_meanwhile_gets_no_question() -> None:
    async def program() -> None:
        async with jobs_lib.Jobs() as jobs:
            stage = Stage(jobs)
            stage.come(1, 2, 3, 4)
            await asyncio.sleep(1)
            for number, is_outage in ((2, False), (3, True)):
                stage.hear(
                    events.GuildDelete(
                        id=models.Snowflake(number), unavailable=is_outage
                    )
                )
            stage.answer(stage.line.nonces[0])
            await asyncio.sleep(1)
            assert [each for _, each in stage.line.asked] == [1, 4]
            stage.answer(stage.line.nonces[1])

            # After the outage, it comes again.
            stage.come(3)
            await asyncio.sleep(1)
            assert [each for _, each in stage.line.asked] == [1, 4, 3]

    in_jumps(program)


def test_a_server_that_comes_again_gets_only_one_more_question() -> None:
    async def program() -> None:
        async with jobs_lib.Jobs() as jobs:
            stage = Stage(jobs)
            stage.come(1, 2)
            await asyncio.sleep(1)
            stage.come(1, 1)
            await asyncio.sleep(1)
            # Nobody waits for the old answer. The other one comes first.
            assert [each for _, each in stage.line.asked] == [1, 2]
            stage.refuse(stage.line.nonces[1], 20)
            await asyncio.sleep(1)
            stage.come(2)
            await asyncio.sleep(30)
            assert [each for _, each in stage.line.asked] == [1, 2, 1]
            stage.answer(stage.line.nonces[2])
            await asyncio.sleep(1)
            assert [each for _, each in stage.line.asked] == [1, 2, 1, 2]

    in_jumps(program)


def test_each_connection_has_a_question_of_its_own() -> None:
    async def program() -> None:
        async with jobs_lib.Jobs() as jobs:
            stage = Stage(jobs, shards=2)
            even, odd = stage.lines
            stage.come(1, 2, 3, 4)
            await asyncio.sleep(1)
            assert (even.servers, odd.servers) == ([2], [1])
            stage.answer(odd.nonces[0])
            await asyncio.sleep(1)
            assert (even.servers, odd.servers) == ([2], [1, 3])

    in_jumps(program)


def test_a_connection_that_is_lost_does_not_hold_up_the_others(
    caplog,
) -> None:
    async def program() -> None:
        async with jobs_lib.Jobs() as jobs:
            stage = Stage(jobs, shards=2)
            even, odd = stage.lines
            even.is_connected = False
            stage.come(2, 4, 6, 1, 3)
            # Nobody answers the other one, and it notices that.
            await asyncio.sleep(people._PATIENCE * 3 + 1)
            assert (even.servers, odd.servers) == ([2], [1, 1, 1, 3])
            stage.answer(odd.nonces[-1])
            await asyncio.sleep(people._PATIENCE)
            stage.come(5)
            await asyncio.sleep(1)
            assert (even.servers, odd.servers) == ([2], [1, 1, 1, 3, 5])

    in_jumps(program)
    (record,) = caplog.records
    assert "does not know everybody in the server 1" in record.getMessage()


@pytest.mark.parametrize(
    "error", [errors.GatewayClosedError(4004, ""), errors.NotConnectedError()]
)
def test_a_gateway_that_is_closed_ends_the_questions(caplog, error) -> None:
    async def program() -> None:
        async with jobs_lib.Jobs() as jobs:
            stage = Stage(jobs)
            stage.line.error = error
            stage.come(1, 2)
            await asyncio.sleep(1)
            assert stage.line.asked == []
            stage.line.error = None
            stage.come(3)
            await asyncio.sleep(1)
            assert [each for _, each in stage.line.asked] == [2]

    in_jumps(program)
    assert not caplog.records
