"""An attribute of an old subclass wins over a property with its name."""

from collections.abc import Callable
import math

import pytest

from phobos import bot
from phobos import cache
from phobos import components
from phobos import gateway
from phobos import intents
from phobos import sharding
from phobos import voice

NOTHING = intents.Intents(0)
SESSION = voice.VoiceSession(
    guild_id=1,
    channel_id=2,
    user_id=3,
    session_id="session",
    token="token",
    endpoint="localhost",
)

BUILDERS: dict[type, Callable[[type], object]] = {
    bot.Bot: lambda kind: kind("token"),
    cache.Cache: lambda kind: kind(voice_states=True),
    gateway.GatewayClient: lambda kind: kind("token", intents=NOTHING),
    sharding.ShardedGateway: lambda kind: kind(
        "token", intents=NOTHING, count=2
    ),
    voice.VoiceClient: lambda kind: kind(SESSION),
}

PROPERTIES = [
    (bot.Bot, "latency", 0.0, math.nan),
    (bot.Bot, "is_connected", True, False),
    (cache.Cache, "voice_states", {1: 2}, {}),
    (gateway.GatewayClient, "latency", 0.0, math.nan),
    (gateway.GatewayClient, "is_connected", True, False),
    (sharding.ShardedGateway, "latency", 0.0, math.nan),
    (sharding.ShardedGateway, "is_connected", True, False),
    (voice.VoiceClient, "is_paused", True, False),
]


@pytest.mark.parametrize("when", ["before", "after"])
@pytest.mark.parametrize(
    ("kind", "name", "own", "usual"),
    PROPERTIES,
    ids=[f"{kind.__name__}.{name}" for kind, name, *_ in PROPERTIES],
)
async def test_what_a_subclass_sets_wins(kind, name, own, usual, when) -> None:
    class Own(kind):
        def __init__(self, *args, **settings) -> None:
            if when == "before":
                setattr(self, name, own)
            super().__init__(*args, **settings)
            if when == "after":
                setattr(self, name, own)

    class Plain(kind): ...

    thing = BUILDERS[kind](Own)
    assert getattr(thing, name) is own
    setattr(thing, name, None)
    assert getattr(thing, name) is None

    # The others are as they were.
    for each in (kind, Plain):
        value = getattr(BUILDERS[kind](each), name)
        assert value is usual or value == usual  # `nan` equals nothing.


@pytest.mark.parametrize(
    ("kind", "name", "own"),
    [each[:3] for each in PROPERTIES],
    ids=[f"{kind.__name__}.{name}" for kind, name, *_ in PROPERTIES],
)
async def test_nobody_changes_what_only_phobos_knows(kind, name, own) -> None:
    thing = BUILDERS[kind](kind)

    with pytest.raises(AttributeError) as caught:
        setattr(thing, name, own)

    assert str(caught.value).startswith(f"{name} only tells you something")


@pytest.mark.parametrize(
    ("kind", "names"),
    [
        (bot.Bot, ("_cache", "_jobs", "_calls", "_add_cache")),
        (cache.Cache, ("_voice_states", "_past")),
        (components.Pages, ("_count_pages", "_show_page")),
    ],
)
def test_phobos_leaves_the_likely_names_to_subclasses(kind, names) -> None:
    """Nobody can know a name with an underscore, so a clash is silent.

    These would be in a class from before 0.0.4, which had no use for
    them. A new part needs a name that nobody thinks of first.
    """

    class Board(components.Pages):
        name = "board"

        async def count(self) -> int:
            return 1

        async def show(self, number: int) -> str:
            return ""

    build = BUILDERS.get(kind, lambda _: Board())

    assert not {*dir(build(kind))} & {*names}
