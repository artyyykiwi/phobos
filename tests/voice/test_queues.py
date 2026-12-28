"""A queue of sounds, in a call without a network and in a real one."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator
import logging

import pytest

import fake_discord
from phobos import audio
from phobos import errors
from phobos import voice
from voice import test_audio
from voice import tones
from voice import towns


class FakeCall:
    """What a test of your own bot would write. It keeps every frame."""

    def __init__(self) -> None:
        self.heard: list[bytes] = []
        self.is_paused = False
        self.is_playing = False
        self.error: Exception | None = None

    def pause(self) -> None:
        self.is_paused = True

    def resume(self) -> None:
        self.is_paused = False

    async def play(self, source: AsyncIterable[bytes]) -> None:
        self.is_playing = True
        try:
            async for frame in source:
                while self.is_paused:
                    await asyncio.sleep(0.001)
                if self.error is not None:
                    raise self.error
                self.heard.append(frame)
                await asyncio.sleep(0.001)
        finally:
            self.is_playing = False


@pytest.fixture
def call() -> FakeCall:
    return FakeCall()


@pytest.fixture(autouse=True)
async def nothing_is_left() -> AsyncIterator[None]:
    yield
    await towns.wait_for_the_end()


async def hears_more(server: fake_discord.FakeVoice, count: int) -> None:
    """Waits until so many sounds of the bot have arrived."""
    await fake_discord.until(
        lambda: len(server.heard_from(towns.BOT)) >= count
    )


async def wait_for_others(known: set[asyncio.Task[object]]) -> None:
    """Waits until every task has ended that is not in this set."""
    await fake_discord.until(lambda: asyncio.all_tasks() <= known)


def titles(player: voice.Player) -> tuple[str | None, list[str | None]]:
    """Returns the title of what plays, and those of what waits."""
    now = player.now.title if player.now else None
    return now, [song.title for song in player.waiting]


async def test_sounds_play_one_after_the_other(call) -> None:
    sounds = [towns.Sound(3, name) for name in ("hum", "bell", "low")]
    async with voice.Player(call) as player:
        for sound in sounds:
            player.add(sound.play(), title=sound.name_all("no", 1)[0].decode())
        await player.wait()
        assert titles(player) == (None, [])

    assert call.heard == [
        frame
        for name in ("hum", "bell", "low")
        for frame in towns.Sound.name_all(name, 3)
    ]
    assert [sound.notes for sound in sounds] == [
        ["starts", "complete", "closed"]
    ] * 3


async def test_the_player_says_what_plays_and_what_waits(call) -> None:
    endless = towns.Sound(None).play()
    async with voice.Player(call) as player:
        assert titles(player) == (None, [])
        player.add(endless, title="radio")
        player.add(towns.Sound().play(), title="one")
        player.add(towns.Sound().play())
        assert titles(player) == (None, ["radio", "one", None])
        await fake_discord.until(lambda: call.heard)
        assert titles(player) == ("radio", ["one", None])
        assert player.now is not None
        assert player.now.source is endless


async def test_a_sound_can_come_much_later(call) -> None:
    async with voice.Player(call) as player:
        await player.wait()  # There is nothing to wait for.
        for name in ("hum", "bell"):
            player.add(towns.Sound(2, name).play())
            await asyncio.wait_for(player.wait(), 5)

    assert call.heard == [b"hum 0", b"hum 1", b"bell 0", b"bell 1"]


async def test_a_sound_that_comes_in_the_last_moment_still_plays(
    call, caplog
) -> None:
    caplog.set_level("INFO")
    late = towns.Sound(2, "bell")

    async def add_late(player: voice.Player) -> None:
        # It waits longer than the program, so it wakes up earlier.
        await player.wait()
        player.add(late.play())

    async with voice.Player(call) as player:
        player.add(towns.Sound(1).play())
        adding = asyncio.create_task(add_late(player))
        await fake_discord.until(lambda: call.heard)
        await player.wait()
        assert adding.done()
        # From here to the end of the block, nobody else can come in.
    assert late.notes == ["starts", "complete", "closed"]
    assert call.heard == [b"hum 0", b"bell 0", b"bell 1"]
    assert not caplog.records


async def test_skip_ends_only_what_plays_now(call, caplog) -> None:
    radio, second = towns.Sound(None), towns.Sound(2, "bell")
    async with voice.Player(call) as player:
        player.skip()  # Nothing plays, so nothing happens.
        player.add(radio.play())
        player.add(second.play())
        await fake_discord.until(lambda: len(call.heard) > 3)
        player.skip()
        player.skip()  # The same sound, and not the next one too.
        await player.wait()

    assert radio.notes == ["starts", "closed"]
    assert call.heard[-2:] == [b"bell 0", b"bell 1"]
    assert not caplog.records


async def test_skip_ends_a_pause_only_after_the_old_sound(
    call, monkeypatch
) -> None:
    # A real call goes on at once, in its own thread. So the old sound
    # would come back for a moment.
    at_resume = []

    def resume() -> None:
        at_resume.append(call.is_playing)
        call.is_paused = False

    monkeypatch.setattr(call, "resume", resume)
    async with voice.Player(call) as player:
        player.add(towns.Sound(None).play())
        player.add(towns.Sound(None, "bell").play())
        await fake_discord.until(lambda: len(call.heard) > 3)
        player.pause()
        assert player.is_paused
        await asyncio.sleep(0.01)
        count = len(call.heard)
        player.skip()
        await fake_discord.until(lambda: len(call.heard) > count + 1)
        assert not player.is_paused
        assert at_resume == [False]

    assert call.heard[count : count + 2] == [b"bell 0", b"bell 1"]


async def test_a_pause_right_after_a_skip_counts(call) -> None:
    async with voice.Player(call) as player:
        player.add(towns.Sound(None).play())
        player.add(towns.Sound(None, "bell").play(), title="bell")
        await fake_discord.until(lambda: call.heard)
        player.skip()
        player.pause()
        await fake_discord.until(lambda: titles(player) == ("bell", []))
        assert player.is_paused
        assert b"bell 0" not in call.heard
        player.resume()
        await fake_discord.until(lambda: b"bell 0" in call.heard)


async def test_stop_empties_the_queue_and_the_player_goes_on(call) -> None:
    radio, second = towns.Sound(None), towns.Sound(2, "bell")
    async with voice.Player(call) as player:
        player.add(radio.play())
        player.add(second.play())
        await fake_discord.until(lambda: call.heard)
        player.pause()
        player.stop()
        await asyncio.wait_for(player.wait(), 5)
        assert titles(player) == (None, [])
        assert not player.is_paused

        player.add(towns.Sound(1, "low").play())
        await player.wait()
        player.stop()  # Nothing plays, so nothing happens.

    assert radio.notes == ["starts", "closed"]
    assert second.notes == []
    assert call.heard[-1] == b"low 0"
    assert b"bell 0" not in call.heard


async def test_the_end_of_the_block_ends_everything(call) -> None:
    radio = towns.Sound(None)
    async with voice.Player(call) as player:
        player.add(radio.play())
        await fake_discord.until(lambda: call.heard)
        player.pause()

    assert radio.notes == ["starts", "closed"]
    # The next sound in this call must not wait for ever.
    assert not call.is_paused
    assert titles(player) == (None, [])


class Resource(AsyncGenerator[bytes]):
    """A sound that holds something open, even if it never plays."""

    def __init__(self, *, error: Exception | None = None) -> None:
        self.closed = 0
        self._error = error

    async def asend(self, value: None, /) -> bytes:
        raise StopAsyncIteration

    async def athrow(self, *_: object) -> bytes:
        raise StopAsyncIteration

    async def aclose(self) -> None:
        self.closed += 1
        if self._error is not None:
            raise self._error


@pytest.mark.parametrize("way", ["stop", "leave", "error", "call", "cancel"])
async def test_what_never_played_is_closed_too(call, caplog, way) -> None:
    first = Resource(error=ZeroDivisionError("cannot close"))
    second = Resource()

    async def program() -> None:
        async with voice.Player(call) as player:
            player.add(towns.Sound(None).play())
            player.add(first, title="first")
            player.add(second)
            await fake_discord.until(lambda: call.heard)
            if way == "stop":
                player.stop()
                await player.wait()
                assert second.closed
            elif way == "error":
                raise LookupError
            elif way == "call":
                call.error = errors.VoiceClosedError("Gone.", code=4014)
                await player.wait()
            elif way == "cancel":
                await player.wait()

    task = asyncio.create_task(program())
    if way == "cancel":
        await fake_discord.until(lambda: len(call.heard) > 3)
        task.cancel()
    await asyncio.wait([task], timeout=5)
    kinds = {"error": LookupError, "call": errors.VoiceClosedError}
    if way == "cancel":
        assert task.cancelled()
    elif way in kinds:
        with pytest.raises(kinds[way]):
            task.result()
    else:
        task.result()

    assert first.closed == second.closed == 1
    (record,) = [each for each in caplog.records if "failed" in each.message]
    assert "'first' failed" in record.message
    assert "cannot close" in caplog.text


class Heavy(Resource):
    """A sound that needs some time to close, as a file does."""

    async def aclose(self) -> None:
        await asyncio.sleep(0.01)
        await super().aclose()


@pytest.mark.parametrize("news", ["end", "skip"])
async def test_news_count_while_old_sounds_close(call, news) -> None:
    heavy = Heavy()

    async def program() -> None:
        async with voice.Player(call) as player:
            player.add(towns.Sound(None).play())
            player.add(heavy)
            await fake_discord.until(lambda: call.heard)
            player.stop()
            await fake_discord.until(lambda: not call.is_playing)
            assert not heavy.closed
            if news == "skip":
                player.pause()
                player.add(towns.Sound(1, "bell").play())
                player.skip()  # It ends the pause, whatever plays.
                await player.wait()
                assert call.heard[-1] == b"bell 0"

    # Once, the player overheard this, and the block never ended.
    await asyncio.wait_for(program(), 5)
    assert heavy.closed == 1


async def test_a_skip_in_the_first_moment_closes_the_sound(call) -> None:
    sound = Resource()
    async with voice.Player(call) as player:
        player.add(sound)
        while player.now is None:
            await asyncio.sleep(0)
        assert not call.is_playing
        player.skip()
        await player.wait()
        assert sound.closed == 1
    assert sound.closed == 1


# Mistakes.


async def broken() -> AsyncGenerator[bytes]:
    yield b"hum"
    raise ZeroDivisionError("a broken file")


async def raw_samples() -> AsyncGenerator[bytes]:
    yield bytes(3_840)


async def unlucky() -> AsyncGenerator[bytes]:
    yield b"hum"
    # It has the class with which a call ends, but it is of another one.
    raise errors.VoiceClosedError("The other call.")


@pytest.mark.parametrize("title", ["Moon", None])
@pytest.mark.parametrize("source", [broken, unlucky])
async def test_a_broken_sound_goes_to_the_log_and_the_next_one_plays(
    call, caplog, source, title
) -> None:
    async with voice.Player(call) as player:
        player.add(source(), title=title)
        player.add(towns.Sound(2, "bell").play())
        await player.wait()

    assert call.heard == [b"hum", b"bell 0", b"bell 1"]
    (record,) = caplog.records
    assert record.levelno == logging.ERROR
    assert (repr(title) if title else source.__name__) in record.message
    assert record.exc_info is not None


async def test_a_sound_that_cannot_close_ends_nothing_else(caplog) -> None:
    async def radio() -> AsyncGenerator[bytes]:
        try:
            while True:
                yield b"hum"
        finally:
            raise errors.VoiceClosedError("The other call.")

    # A real call closes what it does not finish.
    async with (
        fake_discord.FakeVoice() as server,
        towns.two_people(server) as (call, ada),
        towns.listening(ada) as heard,
        voice.Player(call) as player,
    ):
        player.add(radio(), title="radio")
        player.add(towns.Sound(1, "bell").play())
        await fake_discord.until(lambda: heard)
        player.skip()
        await player.wait()
        await fake_discord.until(lambda: b"bell 0" in heard)

    assert "'radio' failed" in caplog.text


async def test_a_sound_that_waits_for_a_cancelled_task_is_no_skip(
    call, caplog
) -> None:
    async def wait() -> AsyncGenerator[bytes]:
        task = asyncio.create_task(asyncio.sleep(10))
        task.cancel()
        await task
        yield b"never"

    async with voice.Player(call) as player:
        player.add(wait(), title="Moon")
        player.add(towns.Sound(1).play())
        await player.wait()

    assert call.heard == [b"hum 0"]
    assert "'Moon' ended, because it waited for something" in caplog.text


@pytest.mark.parametrize("source", ["song.mp3", b"abc", None, broken, [b"x"]])
async def test_what_cannot_play_is_refused_at_once(call, source) -> None:
    async with voice.Player(call) as player:
        with pytest.raises(TypeError, match=r"audio\.open_file") as caught:
            player.add(source)
        assert type(source).__name__ in str(caught.value)
        assert titles(player) == (None, [])


async def test_the_same_sound_twice_is_refused(call) -> None:
    radio = towns.Sound(None).play()
    async with voice.Player(call) as player:
        player.add(towns.Sound(None).play())
        player.add(radio)
        with pytest.raises(ValueError, match="only once"):
            player.add(radio)
        await fake_discord.until(lambda: call.heard)
        player.skip()
        await fake_discord.until(lambda: not player.waiting)
        with pytest.raises(ValueError, match="only once"):
            player.add(radio)


async def test_a_player_works_once_and_only_inside_its_block(call) -> None:
    player = voice.Player(call)
    with pytest.raises(errors.NotConnectedError, match="async with"):
        player.add(towns.Sound().play())
    with pytest.raises(errors.NotConnectedError, match="async with"):
        await player.wait()
    async with player:
        pass
    with pytest.raises(errors.NotConnectedError, match="async with"):
        player.add(towns.Sound().play())
    with pytest.raises(errors.NotConnectedError):
        await player.wait()
    with pytest.raises(errors.AlreadyUsedError, match="Make a new one"):
        async with player:
            pytest.fail("It was used already.")
    assert not call.heard


@pytest.mark.parametrize("has_started", [True, False])
async def test_a_forgotten_wait_is_told(call, caplog, has_started) -> None:
    caplog.set_level("INFO")
    async with voice.Player(call) as player:
        player.add(towns.Sound(None).play())
        if has_started:
            await fake_discord.until(lambda: call.heard)
    assert "await player.wait()" in caplog.text


@pytest.mark.parametrize("way", ["wait", "stop", "error"])
async def test_a_player_that_ends_as_planned_says_nothing(
    call, caplog, way
) -> None:
    caplog.set_level("INFO")

    async def program() -> None:
        async with voice.Player(call) as player:
            player.add(towns.Sound().play())
            if way == "wait":
                await player.wait()
            elif way == "stop":
                player.stop()
                await player.wait()
            else:
                raise LookupError

    task = asyncio.create_task(program())
    await asyncio.wait([task])
    assert isinstance(task.exception(), LookupError) == (way == "error")
    assert not caplog.records


async def test_the_end_of_the_call_ends_the_player(call, caplog) -> None:
    radio = towns.Sound(None)
    async with voice.Player(call) as player:
        player.add(radio.play())
        waiting = asyncio.create_task(player.wait())
        await fake_discord.until(lambda: call.heard)
        call.error = errors.VoiceClosedError("Gone.", code=4014)
        with pytest.raises(errors.VoiceClosedError, match="Gone"):
            await asyncio.wait_for(waiting, 5)

        assert radio.notes == ["starts", "closed"]
        with pytest.raises(errors.VoiceClosedError, match="Gone"):
            player.add(towns.Sound().play())
        with pytest.raises(errors.VoiceClosedError, match="Gone"):
            await player.wait()
        assert titles(player) == (None, [])
        player.skip()
        player.stop()
    assert not caplog.records  # The call itself says why it is over.


async def test_a_call_in_which_something_else_plays_is_told(
    call, caplog
) -> None:
    call.error = errors.AlreadyUsedError("Something else plays.")
    async with voice.Player(call) as player:
        player.add(towns.Sound().play())
        with pytest.raises(errors.AlreadyUsedError):
            await player.wait()
    assert "The player stopped. Something else plays." in caplog.text


async def test_a_second_cancel_does_not_wait_for_a_slow_sound(call) -> None:
    can_close = asyncio.Event()
    closed = []

    async def slow() -> AsyncGenerator[bytes]:
        try:
            while True:
                yield b"hum"
        finally:
            closed.append("begins")
            await can_close.wait()
            closed.append("ends")

    async def program() -> None:
        async with voice.Player(call) as player:
            player.add(slow())
            await player.wait()

    task = asyncio.create_task(program())
    await fake_discord.until(lambda: call.heard)
    task.cancel()
    await fake_discord.until(lambda: closed)
    assert not task.done()
    task.cancel()
    await asyncio.wait([task], timeout=5)
    assert task.cancelled()


class Slow(towns.Sound):
    """A sound that needs some time to close."""

    def __init__(self, *, waits: bool) -> None:
        super().__init__(None)
        self._waits = waits

    async def play(self) -> AsyncGenerator[bytes]:
        try:
            async for frame in super().play():
                yield frame
                if self._waits and frame == b"hum 9":
                    await asyncio.Event().wait()  # No more data comes.
        finally:
            for _ in range(20):
                await asyncio.sleep(0)
            self.notes.append("really closed")


@pytest.mark.parametrize("kind", ["endless", "waiting", "file"])
@pytest.mark.parametrize("way", ["cancel", "skip"])
async def test_two_in_a_row_are_no_error(tmp_path, caplog, way, kind) -> None:
    path = tones.write_sound(tmp_path / "long.wav", seconds=30)
    async with (
        fake_discord.FakeVoice() as server,
        towns.two_people(server) as (call, _),
    ):
        # The second one comes in every step of what the first one does.
        for steps in range(12):
            radio = Slow(waits=kind == "waiting")
            sound = audio.open_file(path) if kind == "file" else radio.play()
            players: list[voice.Player] = []

            async def play(
                sound: AsyncIterable[bytes], players: list[voice.Player]
            ) -> None:
                async with voice.Player(call) as player:
                    player.add(sound, title="song")
                    players.append(player)
                    await player.wait()

            before = len(server.heard_from(towns.BOT))
            tasks = asyncio.all_tasks()
            program = asyncio.create_task(play(sound, players))
            await hears_more(server, before + 3)
            for _ in range(2):
                if way == "cancel":
                    program.cancel()
                else:
                    players[0].skip()
                for _ in range(steps):
                    await asyncio.sleep(0)
            await asyncio.wait([program], timeout=5)
            assert program.cancelled() == (way == "cancel")
            # A second cancel does not wait until it is closed.
            await wait_for_others(tasks)
            assert not test_audio.is_open(path)
            with pytest.raises(StopAsyncIteration):
                await anext(sound)
            assert kind == "file" or radio.notes[-1] == "really closed"
    assert not caplog.records


async def test_a_second_cancel_cuts_off_a_call_that_does_not_end() -> None:
    class Stuck(FakeCall):
        async def play(self, source: AsyncIterable[bytes]) -> None:
            try:
                await asyncio.Event().wait()
            finally:
                self.heard.append(b"ends")
                await asyncio.Event().wait()

    call = Stuck()

    async def program() -> None:
        async with voice.Player(call) as player:
            player.add(towns.Sound().play())
            await fake_discord.until(lambda: player.now)

    task = asyncio.create_task(program())
    await fake_discord.until(lambda: call.heard)
    assert not task.done()
    task.cancel()
    await asyncio.wait([task], timeout=5)
    assert task.cancelled()
    # `nothing_is_left` finds what still runs.


# The volume.


class Adjustable(Resource):
    """An endless sound that can get louder."""

    def __init__(self, volume: float) -> None:
        super().__init__()
        self.volume = volume

    async def asend(self, value: None, /) -> bytes:
        return b"hum"


async def test_the_volume_counts_for_every_sound(call) -> None:
    async with voice.Player(call) as player:
        assert player.volume == 1
        loud, quiet = Adjustable(1), Adjustable(0.5)
        player.add(loud)
        player.add(quiet)
        await fake_discord.until(lambda: call.heard)
        assert (player.now, len(player.waiting)) != (None, 2)
        assert (loud.volume, quiet.volume) == (1, 0.5)
        player.volume = 0.5
        assert (loud.volume, quiet.volume) == (0.5, 0.25)
        later = Adjustable(1)
        player.add(later)
        assert later.volume == 0.5
        # Each change begins with what the sound had at first.
        player.volume = 2
        assert (loud.volume, quiet.volume, later.volume) == (2, 1, 2)
        assert player.volume == 2
        too_loud = Adjustable(1.5)
        player.add(too_loud)
        assert too_loud.volume == 2


@pytest.mark.parametrize("volume", [-0.1, 2.1, 50, float("nan")])
async def test_a_wrong_volume_is_explained(call, volume) -> None:
    player = voice.Player(call)
    with pytest.raises(ValueError, match=r"write 0\.5"):
        player.volume = volume
    assert player.volume == 1


async def test_a_sound_without_a_volume_is_told(call, caplog) -> None:
    async with voice.Player(call) as player:
        player.add(towns.Sound(None).play(), title="Moon")
        assert not caplog.records
        player.volume = 0.5
        assert "'Moon' stays as loud as it is" in caplog.text
        assert "audio.open_file" in caplog.text


# In a real call.


async def test_a_queue_in_a_call_is_always_encrypted(tmp_path) -> None:
    path = tones.write_sound(tmp_path / "tone.wav", seconds=0.2)
    async with towns.open_town() as town:
        async with (
            town.ada() as ada,
            town.join() as call,
            towns.listening(ada) as heard,
            voice.Player(call) as player,
        ):
            player.add(towns.Sound(None).play(), title="radio")
            player.add(audio.open_file(path), title="tone")
            await fake_discord.until(lambda: len(heard) > 3)
            player.pause()
            await fake_discord.until(lambda: town.speaking() == [1, 0])
            count = len(heard)
            player.skip()
            await player.wait()
            await fake_discord.until(lambda: len(heard) == count + 16)

    # The fake raises if one of them could be read by the server.
    assert max(abs(s).max() for s in tones.hear(heard[count + 2 :])) > 5_000


async def test_somebody_ends_the_call_of_a_queue(caplog) -> None:
    async with towns.open_town() as town:
        radio = towns.Sound(None)
        with pytest.raises(errors.VoiceClosedError) as caught:
            async with (
                town.ada(),
                town.join() as call,
                voice.Player(call) as player,
            ):
                player.add(radio.play())
                await fake_discord.until(lambda: town.heard() > 3)
                player.pause()
                await town.channels.move(None)
                await asyncio.wait_for(player.wait(), 5)
        assert caught.value.code == 4014
        assert radio.notes == ["starts", "closed"]
    assert "ERROR" not in caplog.text
