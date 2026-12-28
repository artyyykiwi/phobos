"""A mistake is loud, and it appears before the bot connects."""

import asyncio
import functools
import logging
from typing import Any

import pytest

from bot import bot_room
import fake_discord
from phobos import bot
from phobos import cache
from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import intents
from phobos import interactions
from phobos import listeners
from phobos import plugins
from phobos import shared


class Database:
    """A value that nobody has shared."""


class Clock:
    """One more."""


def add_everything(app: bot.Bot) -> None:
    """Adds something that needs a value to every part of a bot."""

    @app.listen()
    async def on_message(
        event: events.MessageCreate, db: shared.Shared[Database]
    ) -> None: ...

    @app.button("ok", "Okay", components.Empty)
    async def okay(
        context: interactions.Context,
        state: components.Empty,
        db: shared.Shared[Database],
    ) -> None: ...

    @app.command()
    async def show(
        context: interactions.Context, clock: shared.Shared[Clock]
    ) -> None:
        """Show the time."""

    @app.handles_errors
    async def report(
        context: interactions.Context,
        error: Exception,
        clock: shared.Shared[Clock],
    ) -> None: ...

    @app.listen()
    async def on_join(event: events.GuildMemberAdd) -> None: ...


def complaints(caplog) -> list[str]:
    """Returns what Phobos has logged. A busy loop makes asyncio log too."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.name.startswith("phobos")
    ]


async def test_one_error_names_every_mistake_before_anything_connects(
    room,
) -> None:
    app = room.make_bot()
    add_everything(app)

    with pytest.raises(errors.StartError) as info:
        await app.start()

    text = str(info.value)
    for owner, value in (
        ("on_message", "Database"),
        ("The button 'ok'", "Database"),
        ("/show", "Clock"),
        ("report", "Clock"),
    ):
        assert any(
            owner in problem and value in problem
            for problem in info.value.problems
        ), text
    assert "Intents.GUILD_MEMBERS" in text
    assert len(info.value.problems) == 5
    assert all(problem in text for problem in info.value.problems)
    assert room.discord.connections == []
    assert room.api.calls == []


async def test_what_prepares_the_bot_can_share_a_missing_value(
    room, caplog
) -> None:
    app = room.make_bot()
    order = []
    plugin = plugins.Plugin("clocks")

    @plugin.command()
    async def show(
        context: interactions.Context, clock: shared.Shared[Clock]
    ) -> None:
        """Show the time."""

    async def prepare() -> None:
        assert not room.discord.connections
        await app.plugins.load(plugin)
        order.append("prepared")
        app.share(Clock, Clock())

    async with room.running(app, prepare):
        assert order == ["prepared"]
    assert complaints(caplog) == []


async def test_a_value_that_is_still_missing_after_that_stops_the_bot(
    room,
) -> None:
    app = room.make_bot()
    notes: list[str] = []

    async def prepare() -> None:
        await app.plugins.load(bot_room.Noted("first", notes))

        @app.command()
        async def show(
            context: interactions.Context, clock: shared.Shared[Clock]
        ) -> None:
            """Show the time."""

    with pytest.raises(errors.StartError, match="Clock"):
        await app.start(prepare)

    assert notes == ["first loads", "first unloads"]
    assert room.discord.connections == []
    assert room.api.calls == []


async def test_a_deaf_handler_is_found_before_the_bot_is_prepared(
    room,
) -> None:
    app = room.make_bot()
    order = []

    @app.listen()
    async def on_join(event: events.GuildMemberAdd) -> None: ...

    async def prepare() -> None:
        order.append("prepared")

    with pytest.raises(errors.StartError, match="on_join"):
        await app.start(prepare)
    assert order == []


async def test_a_command_that_became_too_large_stops_the_bot(room) -> None:
    app = room.make_bot()
    many = commands.Group("many", "Many commands")
    app.add(many)  # It is still small, so nobody complains.
    for part in range(4):
        inner = commands.Group(f"part{part}", "Some of them")
        many.add(inner)
        for number in range(25):
            inner.command(f"command{number}", "x" * 100)(nothing)

    with pytest.raises(errors.StartError, match="many"):
        await app.start()
    assert room.discord.connections == []


async def nothing(context: interactions.Context) -> None: ...


Wanted = intents.Intents


@pytest.mark.parametrize(
    ("kind", "wanted", "words"),
    [
        (
            events.GuildMemberAdd,
            intents.UNPRIVILEGED,
            ["GuildMemberAdd", "Intents.GUILD_MEMBERS", "developer portal"],
        ),
        (
            events.MessageCreate,
            Wanted.GUILDS,
            [
                "MessageCreate",
                "Intents.GUILD_MESSAGES or intents.Intents.DIRECT_MESSAGES",
            ],
        ),
        (events.ThreadEvent, Wanted.GUILD_MESSAGES, ["Intents.GUILDS"]),
        (events.VoiceStateUpdate, Wanted(0), ["Intents.GUILD_VOICE_STATES"]),
    ],
)
async def test_a_handler_that_can_never_hear_anything_stops_the_bot(
    room, kind, wanted, words
) -> None:
    app = room.make_bot(intents=wanted)

    async def my_handler(event) -> None: ...

    app.subscribe(kind, my_handler)

    with pytest.raises(errors.StartError) as info:
        await app.start()

    (problem,) = info.value.problems
    assert all(word in problem for word in ["my_handler", *words])
    assert ("portal" in problem) == ("portal" in str(words))
    assert room.discord.connections == []


async def test_a_group_needs_an_intent_of_any_of_its_events(
    room, monkeypatch
) -> None:
    # Today, all events of a group need the same intents. Here, they
    # do not.
    kinds = {
        "MESSAGE_CREATE": events.MessageCreate,
        "GUILD_BAN_ADD": events.MessageDelete,
    }
    monkeypatch.setattr(events, "KINDS", kinds)
    app = room.make_bot(intents=Wanted.DIRECT_MESSAGES)

    @app.listen()
    async def my_handler(event: events.MessageEvent) -> None: ...

    async with room.running(app):
        pass


class Birthday(events.Event):
    """An event that the program sends itself."""


@pytest.mark.parametrize(
    ("kind", "wanted"),
    [
        (events.MessageCreate, Wanted.DIRECT_MESSAGES),
        (events.MessageEvent, Wanted.GUILD_MESSAGES),
        (events.Event, Wanted(0)),
        (events.Ready, Wanted(0)),
        (events.InteractionCreate, Wanted(0)),
        (events.UserUpdate, Wanted(0)),
        (events.UnknownEvent, Wanted(0)),
        (Birthday, Wanted(0)),
    ],
)
async def test_a_handler_that_can_hear_something_is_fine(
    room, caplog, kind, wanted
) -> None:
    app = room.make_bot(intents=wanted)

    @app.listen(kind)
    async def my_handler(event) -> None: ...

    with caplog.at_level(logging.WARNING):
        async with room.running(app):
            pass

    assert complaints(caplog) == []


@pytest.mark.parametrize(
    "kind", [events.GuildMemberUpdate, events.MemberEvent]
)
async def test_a_handler_that_hears_only_the_bot_itself_is_a_warning(
    room, caplog, kind
) -> None:
    for wanted in (intents.UNPRIVILEGED, Wanted.GUILD_MEMBERS):
        caplog.clear()
        app = room.make_bot(intents=wanted)

        @app.listen(kind)
        async def on_change(event) -> None: ...

        with caplog.at_level(logging.WARNING):
            async with room.running(app):
                pass

        is_warned = "on_change hears" in caplog.text
        assert is_warned == (wanted == intents.UNPRIVILEGED)
        assert ("| intents.Intents.GUILD_MEM" in caplog.text) == is_warned


@pytest.mark.parametrize("wanted", [Wanted(0), Wanted.GUILD_MEMBERS])
@pytest.mark.parametrize(
    "kind", [events.ApplicationAuthorized, events.LobbyMessageEvent]
)
async def test_a_handler_for_what_only_a_web_server_hears_is_a_warning(
    room, caplog, kind, wanted
) -> None:
    app = room.make_bot(intents=wanted)

    @app.listen(kind)
    async def on_change(event) -> None: ...

    with caplog.at_level(logging.WARNING):
        async with room.running(app):
            pass

    (line,) = complaints(caplog)
    assert line.startswith(f"on_change hears {kind.__name__} only with an")
    assert "endpoint.WebhookEventEndpoint" in line


async def test_a_cache_fits_a_bot_with_the_usual_intents(room, caplog) -> None:
    app = room.make_bot()
    memory = cache.Cache()
    app.add_listener(memory)

    with caplog.at_level(logging.WARNING):
        async with room.running(app):
            await room.discord.send("GUILD_CREATE", {"id": "20"})
            await fake_discord.until(lambda: memory.guilds)

    assert complaints(caplog) == []


async def test_a_plugin_that_comes_later_is_checked_too(room, caplog) -> None:
    app = room.make_bot()

    class Greeter(listeners.NamedListener):
        async def on_guild_member_add(self, event) -> None: ...

    async with room.running(app):
        late = bot_room.Noted("late", [])
        late.add_listener(Greeter())
        await app.plugins.load(late)

    assert "would never hear GuildMemberAdd" in caplog.text


async def test_a_handler_that_comes_later_is_checked_once(
    room, caplog
) -> None:
    app = room.make_bot()
    app.command("ping", "Answer")(nothing)

    async def nobody(event) -> None: ...

    async def nobody_else(event) -> None: ...

    async with room.running(app):
        app.subscribe(events.GuildMemberAdd, nobody)
        app.subscribe(events.MessageCreate, nobody)
        app.subscribe(events.GuildMemberRemove, nobody_else)
        app.add_component(okay)

    assert [text.partition(".")[0] for text in complaints(caplog)] == [
        "nobody would never hear GuildMemberAdd",
        "nobody_else would never hear GuildMemberRemove",
        "The button 'ok' wants 'clock', but no Clock was shared",
    ]


@components.button("ok", "Okay", components.Empty)
async def okay(
    context: interactions.Context,
    state: components.Empty,
    clock: shared.Shared[Clock],
) -> None: ...


@components.button("calm", "Calm", components.Empty)
async def calm_button(
    context: interactions.Context, state: components.Empty
) -> None: ...


async def hear(event) -> None: ...


async def tick() -> None: ...


@pytest.mark.parametrize(
    ("add_something", "is_warned"),
    [
        (lambda app: None, True),
        (lambda app: app.listen(events.Ready)(hear), False),
        (lambda app: app.command("ping", "Answer")(nothing), False),
        (lambda app: app.add_component(calm_button), False),
        (lambda app: app.every(bot_room.SOON)(tick), False),
    ],
    ids=["nothing", "handler", "command", "button", "timer"],
)
async def test_a_bot_that_does_nothing_is_a_warning(
    room, caplog, add_something, is_warned
) -> None:
    app = room.make_bot(prefix=())
    add_something(app)

    async with room.running(app):
        pass

    assert ("app.run() below" in caplog.text) == is_warned


async def test_intents_may_be_a_number(room) -> None:
    app = room.make_bot(intents=513)
    app.listen(events.MessageCreate)(hear)

    async with room.running(app):
        pass


async def test_run_inside_a_loop_says_what_to_write_instead() -> None:
    app = bot.Bot("fake-token")

    with pytest.raises(errors.StartError, match=r"await app\.start\(\)"):
        app.run()


@pytest.mark.parametrize(
    ("make_prepare", "words"),
    [
        (lambda app: app.plugins.load_folder("nothing"), "lambda:"),
        (lambda app: lambda: app.share(Clock, Clock()), "async def"),
        (
            lambda app: functools.partial(app.share, Clock, 5),
            "- Bot.share pre",
        ),
    ],
    ids=["no function", "not async", "a partial shows no values"],
)
async def test_what_prepares_the_bot_must_be_an_async_function(
    room, make_prepare, words
) -> None:
    app: Any = room.make_bot()

    with pytest.raises(errors.StartError, match=words):
        await app.start(make_prepare(app))
    assert room.discord.connections == []


async def test_preparing_fails_loudly_if_it_waits_for_a_cancelled_task(
    room,
) -> None:
    app = room.make_bot()

    async def prepare() -> None:
        task = asyncio.create_task(asyncio.sleep(60))
        task.cancel()
        await task

    # Otherwise it would look as if somebody had stopped the bot.
    with pytest.raises(errors.TaskCancelledError):
        await app.start(prepare)


async def test_a_bot_works_for_one_start_only(room) -> None:
    app = room.make_bot()

    async with room.running(app):
        with pytest.raises(errors.AlreadyUsedError, match="new Bot"):
            await app.start()
        assert room.discord.connection.is_open
    with pytest.raises(errors.AlreadyUsedError, match="new Bot"):
        await app.start()

    assert len(room.discord.connections) == 1
    async with room.running(room.make_bot()):
        assert len(room.discord.connections) == 2


async def test_a_refused_start_unloads_what_was_loaded_before(room) -> None:
    app = room.make_bot()
    notes: list[str] = []
    await app.plugins.load(bot_room.Noted("first", notes))

    @app.listen()
    async def on_join(event: events.GuildMemberAdd) -> None: ...

    with pytest.raises(errors.StartError, match="on_join"):
        await app.start()

    assert notes == ["first loads", "first unloads"]
    assert app.plugins.loaded == {}
    with pytest.raises(errors.AlreadyUsedError, match="new Bot"):
        await app.start()


def test_a_plugin_from_a_loop_that_has_ended_stops_the_bot() -> None:
    app = bot.Bot(bot_room.TOKEN)

    async def prepare() -> None:
        raise AssertionError("The bot has started")

    asyncio.run(app.plugins.load(bot_room.Noted("lost", [])))

    with pytest.raises(errors.PluginError, match="'lost' has ended together"):
        app.run(prepare)


async def test_a_timer_does_not_run_before_the_bot_is_prepared(room) -> None:
    app = room.make_bot()
    order = []

    @app.every(bot_room.SOON)
    async def tick() -> None:
        order.append("tick")

    async def prepare() -> None:
        await asyncio.sleep(0.05)
        order.append("prepared")

    async with room.running(app, prepare):
        await fake_discord.until(lambda: len(order) > 2)

    assert order[0] == "prepared"
