"""The cache knows who is in which voice channel."""

import pytest

from events import cache_stories
from phobos import cache
from phobos import models


def in_voice(memory: cache.Cache, guild_id: int = 1) -> dict[int, int | None]:
    """Returns the channel of each person in a server."""
    states = memory.voice_states[guild_id]
    return {user_id: state.channel_id for user_id, state in states.items()}


def move(memory: cache.Cache, user: int, channel: int | None, **more) -> None:
    where = None if channel is None else str(channel)
    cache_stories.feed(
        memory,
        "VOICE_STATE_UPDATE",
        **{"guild_id": "1", "user_id": str(user), "channel_id": where} | more,
    )


def test_a_server_brings_those_who_are_in_a_voice_channel():
    memory = cache_stories.full(1, 2)

    assert in_voice(memory) == {101: 11}
    state = memory.voice_states[1][101]
    assert state.guild_id == 1  # Discord leaves it out in this list.
    assert state.session_id == "v"


def test_voice_states_follow_their_events():
    memory = cache_stories.full(1, 2)
    move(memory, 100, 11, self_mute=True)
    assert in_voice(memory) == {101: 11, 100: 11}
    assert memory.voice_states[1][100].is_muted
    assert type(memory.voice_states[1][100]) is models.VoiceState

    move(memory, 100, 12)
    assert in_voice(memory) == {101: 11, 100: 12}
    assert not memory.voice_states[1][100].is_muted

    move(memory, 100, None)
    move(memory, 100, None)
    move(memory, 105, None)
    assert in_voice(memory) == {101: 11}
    assert in_voice(memory, 2) == {101: 21}


def test_a_server_is_there_also_when_nobody_talks():
    # Or the usual look at it would fail now and then.
    memory = cache_stories.full()
    cache_stories.feed(
        memory, "GUILD_CREATE", **cache_stories.server(1, voice_states=[])
    )
    assert in_voice(memory) == {}

    move(memory, 100, 11)
    move(memory, 100, None)
    assert in_voice(memory) == {}
    assert 2 not in memory.voice_states


def test_whoever_left_during_an_outage_is_gone_after_it():
    memory = cache_stories.full(1, 2)
    move(memory, 100, 11)
    cache_stories.feed(memory, "GUILD_DELETE", id="1", unavailable=True)
    cache_stories.feed(memory, "GUILD_CREATE", id="2", unavailable=True)
    assert in_voice(memory) == {101: 11, 100: 11}
    assert in_voice(memory, 2) == {101: 21}

    cache_stories.feed(memory, "GUILD_CREATE", **cache_stories.server(1))
    assert in_voice(memory) == {101: 11}


def test_a_new_session_forgets_the_calls_of_servers_that_are_gone():
    memory = cache_stories.full(1, 2)
    ready = {"user": cache_stories.person(9), "session_id": "s"}
    cache_stories.feed(memory, "READY", **ready, guilds=[{"id": "2"}])
    assert set(memory.voice_states) == {2}

    cache_stories.feed(memory, "GUILD_DELETE", id="2")
    assert not memory.voice_states


def test_a_call_without_a_server_does_no_harm():
    memory = cache_stories.full(1)
    before = cache_stories.everything(memory)
    move(memory, 100, 11, guild_id=None)

    assert cache_stories.everything(memory) == before


@pytest.mark.parametrize("keeps", [False, True])
def test_a_cache_from_before_may_have_its_own_voice_states(keeps):
    class Older(cache.Cache):
        """It had to count them itself, and calls that as it likes."""

        def __init__(self) -> None:
            super().__init__(voice_states=keeps)
            self._voice_states: dict[int, int | None] = {}

        def voice_states(self, person: int) -> int | None:
            return self._voice_states.get(person)

    memory = Older()
    cache_stories.feed(memory, "GUILD_CREATE", **cache_stories.server(1))
    for channel in (11, 12):
        event = cache_stories.read(
            "VOICE_STATE_UPDATE",
            {"guild_id": "1", "user_id": "100", "channel_id": str(channel)},
        )
        memory.feed(event)
        memory._voice_states[event.user_id] = event.channel_id

    assert memory.voice_states(100) == 12
    if keeps:
        assert memory.before(event).channel_id == 11
