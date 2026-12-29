"""A call that goes on when somebody moves the bot."""

import asyncio
from collections.abc import AsyncIterator
import contextlib

import pytest

import fake_discord
from phobos import errors
from phobos import voice
from voice import towns

BOT, LOUNGE, STUDIO = towns.BOT, towns.LOUNGE, towns.STUDIO


@pytest.fixture
async def town() -> AsyncIterator[towns.Town]:
    async with towns.open_town() as opened:
        yield opened


@pytest.fixture(autouse=True)
async def nothing_is_left() -> AsyncIterator[None]:
    yield
    await towns.wait_for_the_end()


async def has_left(town: towns.Town) -> None:
    """Waits until the bot is gone, and looks for what it left behind."""
    await fake_discord.until(lambda: town.channels.place is None)
    assert town.channels.wishes == [None, LOUNGE, None]
    assert town.dispatcher.handlers == ()


def read_numbers(heard: list[bytes]) -> list[int]:
    """Returns which frames of a `towns.Sound` somebody heard."""
    return [int(frame.split()[1]) for frame in towns.without_silence(heard)]


# The sound goes on.


@pytest.mark.parametrize("lag", [0, 0.05])
async def test_a_song_goes_on_in_the_other_channel(town, lag) -> None:
    town.lag = lag  # With it, the end of the call is faster than the news.
    async with (
        town.ada() as first,
        town.ada(STUDIO) as second,
        town.join(follow=True) as call,
        towns.listening(first) as before,
        towns.listening(second) as after,
    ):
        assert call.channel_id == LOUNGE
        music = asyncio.create_task(call.play(towns.Sound(40).play()))
        await fake_discord.until(lambda: town.heard() > 5)
        await town.channels.move(STUDIO)
        await asyncio.wait_for(music, 5)
        assert call.channel_id == STUDIO
        assert not call.is_over
        await fake_discord.until(lambda: read_numbers(after)[-1:] == [39])

    numbers = read_numbers(before) + read_numbers(after)
    # No frame comes twice, and only a moment is lost on the way.
    assert numbers == sorted(set(numbers))
    assert len(numbers) >= 35
    await has_left(town)


async def test_the_news_can_come_before_the_end_of_the_call(
    town, monkeypatch
) -> None:
    real = town.channels._end_call
    late: list[asyncio.Task[None]] = []

    async def end_later(channel_id: int, code: int) -> None:
        async def end() -> None:
            await asyncio.sleep(0.2)
            await real(channel_id, code)

        late.append(asyncio.create_task(end()))

    monkeypatch.setattr(town.channels, "_end_call", end_later)
    async with town.ada(), town.ada(STUDIO), town.join(follow=True) as call:
        music = asyncio.create_task(call.play(towns.Sound(None).play()))
        await fake_discord.until(lambda: town.heard() > 3)
        await town.channels.move(STUDIO)
        await fake_discord.until(lambda: town.heard(STUDIO) > 3)
        assert not late[0].done()  # Phobos has hung up by itself.
        await asyncio.wait(late)
        count = town.heard(STUDIO)
        await fake_discord.until(lambda: town.heard(STUDIO) > count + 3)
        music.cancel()
        await asyncio.wait([music])
    await has_left(town)


async def test_a_new_voice_server_is_a_move_too(town) -> None:
    async with town.ada(), town.join(follow=True) as call:
        music = asyncio.create_task(call.play(towns.Sound(None).play()))
        await fake_discord.until(lambda: town.heard() > 3)
        await town.channels.change_server()
        old = town.heard()
        await fake_discord.until(lambda: town.heard() > old + 10)
        assert call.channel_id == LOUNGE
        music.cancel()
        await asyncio.wait([music])
    await has_left(town)


async def test_a_bot_can_go_away_and_come_back(town) -> None:
    async with town.ada(), town.ada(STUDIO), town.join(follow=True) as call:
        music = asyncio.create_task(call.play(towns.Sound(None).play()))
        for place in (STUDIO, LOUNGE, STUDIO):
            count = town.heard(place)
            await town.channels.move(place)
            await fake_discord.until(
                lambda count=count, place=place: town.heard(place) > count + 3
            )
            assert call.channel_id == place
        music.cancel()
        await asyncio.wait([music])
    await has_left(town)


async def test_several_moves_at_once_end_in_the_last_channel(town) -> None:
    async with town.ada(), town.ada(STUDIO), town.join(follow=True) as call:
        music = asyncio.create_task(call.play(towns.Sound(None).play()))
        await fake_discord.until(lambda: town.heard() > 3)
        for place in (STUDIO, LOUNGE, STUDIO):
            await town.channels.move(place)
        await fake_discord.until(lambda: town.heard(STUDIO) > 5)
        assert call.channel_id == STUDIO
        assert not music.done()
        music.cancel()
        await asyncio.wait([music])
    await has_left(town)


async def test_a_pause_goes_along(town) -> None:
    async with town.ada(), town.ada(STUDIO), town.join(follow=True) as call:
        music = asyncio.create_task(call.play(towns.Sound(None).play()))
        await fake_discord.until(lambda: town.heard() > 3)
        call.pause()
        await town.channels.move(STUDIO)
        await fake_discord.until(lambda: call.channel_id == STUDIO)
        await call.wait_until_encrypted()
        await asyncio.sleep(0.1)
        assert call.is_paused
        assert not town.heard(STUDIO)
        call.resume()
        await fake_discord.until(lambda: town.heard(STUDIO) > 3)
        music.cancel()
        await asyncio.wait([music])


async def test_a_player_plays_its_queue_in_the_other_channel(town) -> None:
    async with (
        town.ada(),
        town.ada(STUDIO) as ada,
        towns.listening(ada) as heard,
        town.join(follow=True) as call,
        voice.Player(call) as player,
    ):
        player.add(towns.Sound(30, "first").play())
        player.add(towns.Sound(5, "last").play())
        await fake_discord.until(lambda: town.heard() > 3)
        await town.channels.move(STUDIO)
        await asyncio.wait_for(player.wait(), 5)
        await fake_discord.until(lambda: b"last 4" in heard)
    await has_left(town)


# Who hears the bot, and whom it hears.


async def test_nothing_leaves_before_the_new_channel_has_keys(town) -> None:
    studio = town.channels.rooms[STUDIO]
    studio.version = 0  # As in a stage channel.
    studio.heartbeat_interval = 0.05
    async with town.ada(), town.ada(STUDIO), town.join(follow=True) as call:
        music = asyncio.create_task(call.play(towns.Sound(None).play()))
        await fake_discord.until(lambda: town.heard() > 3)
        await town.channels.move(STUDIO)
        await fake_discord.until(lambda: call.channel_id == STUDIO)
        await fake_discord.until(
            lambda: studio.callers[1:] and studio.callers[1].identify
        )
        assert call.privacy_code is None
        await towns.pass_time(studio)
        assert not studio.sounds
        assert not music.done()
        music.cancel()
        await asyncio.wait([music])


async def test_the_song_waits_for_somebody_in_an_empty_channel(town) -> None:
    async with town.ada(), town.join(follow=True) as call:
        assert call.members == {towns.ADA}
        music = asyncio.create_task(call.play(towns.Sound(20).play()))
        await fake_discord.until(lambda: town.heard() > 3)
        await town.channels.move(STUDIO)
        await fake_discord.until(lambda: call.channel_id == STUDIO)
        assert call.members == frozenset()
        async with town.ada(STUDIO):
            await asyncio.wait_for(music, 5)
            assert call.members == {towns.ADA}
            assert town.heard(STUDIO)
    await has_left(town)


async def test_a_loop_hears_the_people_of_the_other_channel(town) -> None:
    places: list[tuple[int, bytes]] = []

    async def listen(call: voice.VoiceClient) -> None:
        async for packet in call:
            places.append((call.channel_id, packet.opus))

    async with (
        town.ada() as first,
        town.ada(STUDIO) as second,
        town.join(follow=True) as call,
    ):
        ears = asyncio.create_task(listen(call))
        await asyncio.sleep(0)
        await first.play(towns.Sound(3, "here").play())
        await fake_discord.until(lambda: (LOUNGE, b"here 2") in places)
        await town.channels.move(STUDIO)
        await fake_discord.until(lambda: call.channel_id == STUDIO)
        await call.wait_until_encrypted()
        await second.play(towns.Sound(3, "hello").play())
        await fake_discord.until(lambda: (STUDIO, b"hello 2") in places)
        ears.cancel()
        await asyncio.wait([ears])
    # Whoever keeps the sound knows where somebody said it.
    assert {
        (place, frame.split()[0])
        for place, frame in places
        if frame != (fake_discord.SILENCE)
    } == {(LOUNGE, b"here"), (STUDIO, b"hello")}


# What still ends the call.


async def test_a_bot_that_is_thrown_out_is_told_at_once(town) -> None:
    sound = towns.Sound(None)
    with pytest.raises(errors.VoiceClosedError) as caught:
        async with town.ada(), town.join(follow=True) as call:
            music = asyncio.create_task(call.play(sound.play()))
            await fake_discord.until(lambda: town.heard() > 3)
            await town.channels.move(None)
            async with asyncio.timeout(1):  # A move may take longer.
                await music
    assert caught.value.code == 4014
    assert sound.notes == ["starts", "closed"]
    await has_left(town)


async def test_a_voice_server_that_refuses_the_move_ends_the_call(
    town, monkeypatch
) -> None:
    monkeypatch.setattr("phobos.voice.client._MOVE_SECONDS", 0.1)
    town.channels.rooms[STUDIO].refusal = 4006
    async with town.ada():
        with pytest.raises(errors.VoiceClosedError) as caught:
            async with town.join(follow=True) as call:
                await town.channels.move(STUDIO)
                await asyncio.wait_for(call.play(towns.Sound(None).play()), 5)
    assert caught.value.code == 4006
    await has_left(town)


async def test_a_cancel_on_the_way_leaves_the_other_channel(town) -> None:
    async def play() -> None:
        async with town.join(follow=True) as call:
            await call.play(towns.Sound(None).play())

    async with town.ada():
        for steps in (0, 1, 3, 10):
            music = asyncio.create_task(play())
            count = town.heard()
            await fake_discord.until(lambda count=count: town.heard() > count)
            await town.channels.move(STUDIO)
            for _ in range(steps):
                await asyncio.sleep(0.001)
            music.cancel()
            await asyncio.wait([music])
            assert music.cancelled()
            await fake_discord.until(lambda: town.channels.place is None)
            assert town.dispatcher.handlers == ()


async def test_the_place_stays_taken_during_a_move(town) -> None:
    town.lag = 0.1
    async with town.ada(), town.ada(STUDIO), town.join(follow=True) as call:
        await town.channels.move(STUDIO)
        while call.channel_id == LOUNGE:
            with contextlib.suppress(errors.AlreadyUsedError):
                async with town.join():
                    pytest.fail("Two calls at once.")
            await asyncio.sleep(0.01)
        await asyncio.wait_for(call.play(towns.Sound(2).play()), 5)


async def test_the_same_ticket_again_does_not_move_the_call(town) -> None:
    async with town.ada(), town.join(follow=True) as call:
        used = town.lounge.find(BOT)
        # Discord may say it twice, such as after a short outage.
        for _ in range(3):
            await town.channels.send_server()
        await asyncio.wait_for(call.play(towns.Sound(10).play()), 5)
        assert used.is_open
    await has_left(town)


async def test_a_call_that_is_over_ignores_the_tickets_of_the_next_one(
    town, caplog
) -> None:
    async with town.ada(), town.join(follow=True) as old:
        await town.channels.move(None)
        await fake_discord.until(lambda: old.is_over)
        async with town.join() as new:
            await asyncio.wait_for(new.play(towns.Sound(3).play()), 5)
            assert old.channel_id == LOUNGE
    await fake_discord.until(lambda: town.channels.place is None)
    assert "ERROR" not in caplog.text


# Without `voice.join`. The person has the tickets.


@pytest.fixture
async def server() -> AsyncIterator[fake_discord.FakeVoice]:
    async with fake_discord.FakeVoice(LOUNGE) as opened:
        yield opened


async def test_a_call_waits_only_for_a_moment(server, monkeypatch) -> None:
    monkeypatch.setattr("phobos.voice.client._MOVE_SECONDS", 0.2)
    session = towns.visit(server, BOT)._session
    async with (
        towns.visit(server),
        voice.VoiceClient(session, follow=True) as call,
    ):
        await call.wait_until_encrypted()
        await server.find(BOT).close(4014)
        with pytest.raises(errors.VoiceClosedError) as caught:
            await asyncio.wait_for(call.play(towns.Sound(None).play()), 5)
        assert caught.value.code == 4014
        assert call.is_over
        with pytest.raises(errors.VoiceClosedError):
            call.move(session)


async def test_a_call_that_does_not_follow_says_how(server) -> None:
    async with towns.visit(server, BOT) as call:
        with pytest.raises(ValueError, match="follow=True"):
            call.move(call._session)


async def test_only_a_ticket_moves_a_call(server) -> None:
    session = towns.visit(server, BOT)._session
    client = voice.VoiceClient(session, follow=True)
    with pytest.raises(errors.NotConnectedError):
        client.move(session)
    async with client as call:
        with pytest.raises(ValueError, match="VoiceSession"):
            call.move(STUDIO)
