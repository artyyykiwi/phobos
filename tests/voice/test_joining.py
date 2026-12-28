"""Joining a voice channel, and leaving it whatever happens."""

import asyncio
from collections.abc import AsyncIterator
import contextlib

import pytest

import fake_discord
from phobos import errors
from phobos import gateway
from phobos import intents
from phobos import listeners
from phobos import voice
from voice import towns

BOT, GUILD, LOUNGE, STUDIO = towns.BOT, towns.GUILD, towns.LOUNGE, towns.STUDIO


@pytest.fixture
async def town() -> AsyncIterator[towns.Town]:
    async with towns.open_town() as opened:
        yield opened


@pytest.fixture(autouse=True)
async def nothing_is_left() -> AsyncIterator[None]:
    yield
    await towns.wait_for_the_end()


@pytest.fixture
def short_answer(monkeypatch) -> None:
    """For everything that Discord never answers."""
    monkeypatch.setattr("phobos.voice.joining._ANSWER_SECONDS", 0.2)


async def has_left(town: towns.Town) -> None:
    """Waits until the bot is gone, and looks for what it left behind."""
    await fake_discord.until(lambda: town.channels.wishes[-1] is None)
    assert town.channels.place is None
    assert town.dispatcher.handlers == ()


async def fail_to_join(town: towns.Town, **changes) -> errors.VoiceClosedError:
    """Returns the reason why the bot does not get into the call."""
    with pytest.raises(errors.VoiceClosedError) as caught:
        async with asyncio.timeout(10), town.join(**changes):
            pytest.fail("The bot is in the call.")
    return caught.value


# What everyone wants.


async def test_a_bot_joins_plays_and_leaves(town) -> None:
    async with (
        town.ada() as ada,
        town.join() as call,
        towns.listening(ada) as heard,
    ):
        assert call.members == {towns.ADA}
        await call.play(towns.Sound(5).play())
        await fake_discord.until(lambda: len(heard) == 10)
        caller = town.lounge.find(BOT)

    await has_left(town)
    # The first goodbye is for a bot that is in the channel already.
    assert town.channels.wishes == [None, LOUNGE, None]
    assert towns.without_silence(heard) == towns.Sound.name_all("hum", 5)
    assert caller.close_code == 1000


async def test_no_sound_leaves_before_everybody_uses_the_keys(town) -> None:
    town.lounge.first_transition = 7
    town.lounge.starts_transitions = False
    town.lounge.heartbeat_interval = 0.05
    is_in = asyncio.Event()

    async def play() -> None:
        async with town.join() as call:
            is_in.set()
            await call.play(towns.Sound(5).play())

    async with town.ada() as ada, towns.listening(ada) as heard:
        music = asyncio.create_task(play())
        ready = fake_discord.VoiceOpcode.TRANSITION_READY
        await fake_discord.until(
            lambda: (
                [each for each in town.lounge.callers if each.payloads(ready)]
                == town.lounge.callers
                and len(town.lounge.callers) == 2
            )
        )
        await towns.pass_time(town.lounge)
        assert not is_in.is_set()

        await town.lounge.start_transitions()
        await fake_discord.until(lambda: len(heard) == 10)
        await music


async def test_the_bot_waits_for_the_first_person(town) -> None:
    async def play() -> None:
        async with town.join(seconds=None) as call:
            await call.play(towns.Sound(3).play())

    music = asyncio.create_task(play())
    await fake_discord.until(lambda: town.lounge.callers)
    assert not music.done()
    async with town.ada() as ada, towns.listening(ada) as heard:
        await fake_discord.until(lambda: len(heard) == 8)
        await music


async def test_a_bot_that_is_there_already_gets_a_new_ticket(town) -> None:
    # Discord sends no second one for the same channel.
    await town.client.update_voice_state(GUILD, LOUNGE)
    await fake_discord.until(lambda: town.channels.place == LOUNGE)

    async with town.ada(), town.join() as call:
        await call.play(towns.Sound(1).play())
    await has_left(town)


async def test_a_bot_in_another_channel_changes_over(town) -> None:
    await town.client.update_voice_state(GUILD, STUDIO)
    await fake_discord.until(lambda: town.channels.place == STUDIO)

    async with town.ada(), town.join() as call:
        assert town.channels.place == LOUNGE
        await call.play(towns.Sound(1).play())
    await has_left(town)


async def test_the_bot_can_show_that_it_does_not_listen(town) -> None:
    async with town.ada():
        async with town.join(self_deaf=True):
            assert town.channels.states[-1]["self_deaf"]
            assert not town.channels.states[-1]["self_mute"]
        async with town.join(self_mute=True):
            assert town.channels.states[-1]["self_mute"]
            assert not town.channels.states[-1]["self_deaf"]


# Two at once.


async def test_a_second_join_is_refused_and_the_first_goes_on(town) -> None:
    async with town.ada(), town.join() as call:
        for channel_id in (LOUNGE, STUDIO):
            with pytest.raises(errors.AlreadyUsedError, match="server 20"):
                async with town.join(channel_id):
                    pytest.fail("Two calls at once.")
        assert town.channels.wishes == [None, LOUNGE]
        await call.play(towns.Sound(1).play())
    await has_left(town)

    async with town.ada(), town.join():
        pass


async def test_a_second_join_is_refused_while_the_first_is_on_its_way(
    town,
) -> None:
    async def wait() -> None:
        async with town.join():
            pytest.fail("Nobody is there to share keys with.")

    first = asyncio.create_task(wait())
    await fake_discord.until(lambda: town.channels.wishes)
    with pytest.raises(errors.AlreadyUsedError):
        async with town.join():
            pytest.fail("Two calls at once.")
    first.cancel()
    await asyncio.wait([first], timeout=5)
    await has_left(town)


async def test_a_second_join_is_refused_before_discord_has_answered(
    town,
) -> None:
    town.channels.closed.add(LOUNGE)

    async def wait() -> None:
        async with town.join():
            pytest.fail("Discord does not let the bot in.")

    first = asyncio.create_task(wait())
    await fake_discord.until(lambda: LOUNGE in town.channels.wishes)
    with pytest.raises(errors.AlreadyUsedError, match="try again"):
        async with asyncio.timeout(5), town.join(STUDIO):
            pytest.fail("Two calls at once.")
    first.cancel()
    await asyncio.wait([first], timeout=5)
    await has_left(town)


@pytest.mark.usefixtures("short_answer")
async def test_each_server_has_a_call_of_its_own(town) -> None:
    async with town.ada(), town.join():
        assert town.dispatcher.handlers == ()  # Nothing waits any more.
        # The fake has no other server, so nobody answers this one.
        assert "CONNECT" in str(await fail_to_join(town, guild_id=99))


# A call that is over, while its block goes on.


@pytest.mark.parametrize("what", ["kick", "move", "server", "cut"])
async def test_a_new_call_takes_the_place_of_one_that_is_over(
    town, what
) -> None:
    async with town.ada() as ada, contextlib.AsyncExitStack() as blocks:
        old = await blocks.enter_async_context(town.join())
        if what == "cut":
            town.lounge.find(BOT).drop()
        elif what == "server":
            await town.channels.change_server()
        else:
            await town.channels.move(STUDIO if what == "move" else None)
        with pytest.raises(errors.VoiceClosedError):
            await asyncio.wait_for(old.play(towns.Sound(None).play()), 5)

        async with town.join() as new, towns.listening(ada) as heard:
            # The end of the old block must not end the new call.
            await blocks.aclose()
            await new.play(towns.Sound(3).play())
            await fake_discord.until(lambda: len(heard) >= 8)
            with pytest.raises(errors.AlreadyUsedError):
                async with town.join():
                    pytest.fail("Two calls at once.")
        assert town.channels.wishes.count(LOUNGE) == 2
    await has_left(town)

    async with town.ada(), town.join():
        pass


async def test_the_place_of_a_call_that_is_over_is_given_once(town) -> None:
    async with town.ada():
        async with town.join() as old:
            await town.channels.move(None)
            with pytest.raises(errors.VoiceClosedError):
                await asyncio.wait_for(old.play(towns.Sound(None).play()), 5)

            async with town.join():
                await town.channels.move(None)
            assert old.is_over
        # The second one has said goodbye, and the first one is quiet.
        async with town.join() as new:
            assert not new.is_over
            wanted = [None, LOUNGE] * 2 + [None] + [None, LOUNGE]
            assert town.channels.wishes == wanted
    await has_left(town)


# A ticket that is older than the join. Discord refuses it.


async def test_a_join_right_after_a_cancelled_one_works(town) -> None:
    town.lag = 0.05

    async def play() -> None:
        async with town.join():
            pytest.fail("Somebody has cancelled this.")

    async with town.ada():
        for steps in (0, 1, 5):
            first = asyncio.create_task(play())
            await fake_discord.until(lambda: town.channels.place == LOUNGE)
            for _ in range(steps):
                await asyncio.sleep(0)
            first.cancel()
            await asyncio.wait([first])
            async with town.join() as call:
                await asyncio.wait_for(call.play(towns.Sound(2).play()), 5)
            await has_left(town)


async def test_a_bot_can_follow_a_move_at_once(town) -> None:
    town.lag = 0.05  # The end of the call is faster than the news.
    async with town.ada(), town.ada(STUDIO):
        with pytest.raises(errors.VoiceClosedError):
            async with town.join() as call:
                music = asyncio.create_task(
                    call.play(towns.Sound(None).play())
                )
                await fake_discord.until(lambda: town.heard() > 3)
                await town.channels.move(STUDIO)
                await asyncio.wait_for(music, 5)

        async with town.join(STUDIO) as call:
            await asyncio.wait_for(call.play(towns.Sound(2).play()), 5)
        assert town.heard(STUDIO) == 2
    await has_left(town)


async def test_the_same_ticket_again_changes_nothing(town) -> None:
    async with contextlib.AsyncExitStack() as blocks:
        joining = asyncio.create_task(blocks.enter_async_context(town.join()))
        await fake_discord.until(lambda: town.lounge.callers)
        [first] = town.lounge.callers
        # Discord may say it twice, such as after a short outage.
        for _ in range(3):
            await town.channels.send_server()
        async with town.ada():
            await joining
        assert first.is_open
    await has_left(town)


async def test_the_place_is_taken_while_the_ticket_changes(town) -> None:
    town.lag = 0.05
    async with town.ada():
        async with contextlib.AsyncExitStack() as blocks:
            joining = asyncio.create_task(
                blocks.enter_async_context(town.join())
            )
            await fake_discord.until(lambda: town.lounge.callers[1:])
            # Discord sends the bot to another computer meanwhile.
            await town.channels.change_server()
            refused = 0
            while not joining.done():
                with contextlib.suppress(errors.AlreadyUsedError):
                    async with town.join():
                        pytest.fail("Two calls at once.")
                refused += 1
                await asyncio.sleep(0.001)
            assert refused
            await joining.result().play(towns.Sound(2).play())
    await has_left(town)


# Discord does not let the bot in.


@pytest.mark.usefixtures("short_answer")
async def test_a_silent_refusal_names_every_usual_reason(town) -> None:
    town.channels.closed.add(LOUNGE)
    error = await fail_to_join(town)
    for word in (
        "channel 2",
        "0.2 seconds",
        "VIEW_CHANNEL",
        "CONNECT",
        "full",
        "GUILD_VOICE_STATES",
    ):
        assert word in str(error)
    assert error.code is None
    await has_left(town)

    town.channels.closed.clear()
    async with town.ada(), town.join():
        pass


@pytest.mark.usefixtures("short_answer")
async def test_a_bot_without_a_connection_blames_no_permission(town) -> None:
    await fake_discord.until(lambda: town.client.is_connected)
    town.discord.is_silent = True
    town.discord.connection.drop()
    await fake_discord.until(lambda: not town.client.is_connected)

    error = await fail_to_join(town)
    assert "channel 2 within 0.2 seconds" in str(error)
    assert "the bot or one of its shards has no connection" in str(error)
    assert "try again" in str(error)
    assert "CONNECT" not in str(error)


@pytest.mark.usefixtures("short_answer")
async def test_without_the_intent_the_bot_does_not_wait_for_ever() -> None:
    wanted = intents.Intents.GUILDS
    async with towns.open_town(intents=wanted) as town:
        assert "GUILD_VOICE_STATES" in str(await fail_to_join(town))
        await has_left(town)


@pytest.mark.usefixtures("short_answer")
async def test_a_bot_never_plays_in_another_channel_than_wanted(
    town, monkeypatch
) -> None:
    # Somebody drags the bot away in the moment in which it comes.
    real = town.channels.move

    async def drag(channel_id: int | None) -> None:
        await real(None if channel_id is None else STUDIO)

    monkeypatch.setattr(town.channels, "move", drag)
    async with town.ada(STUDIO):
        assert "channel 2" in str(await fail_to_join(town))
    assert town.channels.wishes == [None, LOUNGE, None]
    assert not town.channels.rooms[STUDIO].heard_from(BOT)


async def test_an_empty_channel_is_explained(town) -> None:
    text = str(await fail_to_join(town, seconds=0.2))
    assert "within 0.2 seconds. Nobody else was in the channel" in text
    await has_left(town)


async def test_a_call_without_encryption_is_explained(town) -> None:
    town.lounge.version = 0
    async with town.ada():
        error = await fail_to_join(town, seconds=0.5)
    assert "stage channels" in str(error)
    await has_left(town)
    assert not town.lounge.sounds


async def test_a_voice_server_that_refuses_is_explained(town) -> None:
    town.lounge.refusal = 4006
    assert (await fail_to_join(town)).code == 4006
    await has_left(town)


@pytest.mark.parametrize("channel_id", [None, "2"])
async def test_a_missing_channel_is_found_before_discord_hears_of_it(
    town, channel_id
) -> None:
    kind = type(channel_id).__name__
    with pytest.raises(ValueError, match=f"ID of a voice channel.*{kind}"):
        async with town.join(channel_id):
            pytest.fail("There is no channel.")

    assert town.channels.wishes == []
    assert town.dispatcher.handlers == ()


async def test_a_closed_gateway_blocks_nothing_for_later(town) -> None:
    closed = gateway.GatewayClient("x", intents=intents.UNPRIVILEGED)
    for _ in range(2):
        with pytest.raises(errors.NotConnectedError, match="GatewayClient"):
            async with voice.join(
                closed,
                town.dispatcher,
                user_id=BOT,
                guild_id=GUILD,
                channel_id=LOUNGE,
            ):
                pytest.fail("The gateway is closed.")
    assert town.dispatcher.handlers == ()


# The end, on purpose or not.


async def test_an_error_inside_goes_on_and_the_bot_leaves(town) -> None:
    with pytest.raises(ZeroDivisionError):
        async with town.ada(), town.join():
            raise ZeroDivisionError
    await has_left(town)


async def test_a_cancel_at_any_moment_leaves_nothing_behind(town) -> None:
    async def play() -> None:
        async with town.join() as call:
            await call.play(towns.Sound(None).play())

    async with town.ada():
        for step in range(0, 60, 3):
            music = asyncio.create_task(play())
            await asyncio.sleep(step / 1000)
            music.cancel()
            await asyncio.wait([music], timeout=5)
            assert music.cancelled()
            assert town.dispatcher.handlers == ()
            # Each wish came with a goodbye, but the last can be on its
            # way. A new join must work at once.
        async with town.join() as call:
            await call.play(towns.Sound(1).play())
    await has_left(town)


async def test_a_cancel_while_discord_is_silent_still_says_goodbye(
    town,
) -> None:
    town.channels.closed.add(LOUNGE)

    async def wait() -> None:
        async with town.join():
            pytest.fail("The channel is full.")

    task = asyncio.create_task(wait())
    await fake_discord.until(lambda: LOUNGE in town.channels.wishes)
    task.cancel()
    await asyncio.wait([task], timeout=5)
    assert task.cancelled()
    await has_left(town)
    assert town.channels.wishes == [None, LOUNGE, None]


@pytest.mark.parametrize(
    ("what", "code"),
    [("kick", 4014), ("move", 4014), ("server", 4022), ("cut", None)],
)
async def test_everything_that_ends_the_call_ends_the_block(
    town, what, code
) -> None:
    sound = towns.Sound(None)
    with pytest.raises(errors.VoiceClosedError) as caught:
        async with town.ada(), town.join() as call:
            music = asyncio.create_task(call.play(sound.play()))
            await fake_discord.until(lambda: town.heard() > 3)
            if what == "cut":
                town.lounge.find(BOT).drop()
            elif what == "server":
                await town.channels.change_server()
            else:
                await town.channels.move(STUDIO if what == "move" else None)
            await asyncio.wait_for(music, 5)

    assert caught.value.code == code
    assert sound.notes == ["starts", "closed"]
    # Also after a move, the bot does not stay in the other channel.
    await has_left(town)


async def test_a_gateway_that_is_gone_hides_no_other_error(town) -> None:
    class Gone:
        """Works until the bot is in the call."""

        is_gone = False

        async def update_voice_state(self, *place, **states) -> None:
            if self.is_gone:
                raise errors.NotConnectedError("The gateway is closed.")
            await town.client.update_voice_state(*place, **states)

    gone = Gone()
    with pytest.raises(ZeroDivisionError):
        async with (
            town.ada(),
            voice.join(
                gone,
                town.dispatcher,
                user_id=BOT,
                guild_id=GUILD,
                channel_id=LOUNGE,
            ),
        ):
            gone.is_gone = True
            raise ZeroDivisionError
    assert town.dispatcher.handlers == ()


async def test_a_dispatcher_that_refuses_blocks_nothing(town) -> None:
    class Broken(listeners.Dispatcher):
        def subscribe(self, event_type, function):
            raise errors.ListenerError("no")

    for _ in range(2):
        with pytest.raises(errors.ListenerError, match="no"):
            async with voice.join(
                town.client,
                Broken(),
                user_id=BOT,
                guild_id=GUILD,
                channel_id=LOUNGE,
            ):
                pytest.fail("Nobody hears the events.")
