"""Slash commands appear by themselves, and only when they changed."""

import asyncio
import functools
import logging

import pytest

from bot import bot_room
import fake_discord
from phobos import commands
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import models
from phobos import plugins
from phobos.gateway import limits
from plugins import plugin_room

PLUGIN = """
from phobos import interactions
from phobos import plugins

plugin = plugins.Plugin("dice")


@plugin.command()
async def {name}(context: interactions.Context) -> None:
    '''Roll a die.'''
"""


async def nothing(context: interactions.Context) -> None: ...


def with_command(name: str) -> plugins.Plugin:
    """Returns a plugin with one command."""
    plugin = plugins.Plugin(f"plugin-{name}")
    plugin.command(name, "Answer")(nothing)
    return plugin


async def settle(app, room, ada) -> None:
    """Waits until everything that was asked before is over.

    The bot reads events in order. So when it has heard this one, it has
    heard the earlier ones, and an upload would have begun.
    """
    heard = []

    async def note(event: events.MessageCreate) -> None:
        heard.append(event)

    remove = app.subscribe(events.MessageCreate, note)
    await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
    await fake_discord.until(lambda: heard)
    await app.rest.send_message(5, "still here")
    remove()


@pytest.fixture
def ada(room) -> fake_discord.FakePerson:
    return fake_discord.FakePerson(room.api)


async def test_the_commands_appear_once_and_a_reconnect_changes_nothing(
    room, ada, monkeypatch
) -> None:
    quick = functools.partial(limits.Backoff, first=0.05)
    monkeypatch.setattr(limits, "Backoff", quick)
    app = room.make_bot()
    app.command("ping", "Answer")(nothing)
    app.user_command("Greet")(nothing_to_a_person)

    async with room.running(app):
        await fake_discord.until(room.uploads)
        room.discord.connection.drop()  # It resumes the old session.
        await fake_discord.until(lambda: len(room.discord.connections) == 2)
        await settle(app, room, ada)
        await room.discord.connection.close(4009)  # Now it needs a new one.
        await fake_discord.until(lambda: len(room.discord.sessions) == 2)
        await settle(app, room, ada)

    assert room.uploads() == [["ping", "Greet"]]


async def nothing_to_a_person(
    context: interactions.Context, person: models.User
) -> None: ...


async def test_a_bot_without_commands_leaves_those_of_others_alone(
    room, ada
) -> None:
    app = room.make_bot()

    async with room.running(app):
        await settle(app, room, ada)
        assert room.uploads() == []
        await app.upload_commands()  # This is how you remove them.

    assert room.uploads() == [[]]


async def test_the_command_of_an_activity_stays_after_every_upload(
    room, ada, caplog
) -> None:
    launch = {"id": "7", "type": 4, "name": "launch", "handler": 2}
    room.api.commands = [launch | {"application_id": "9", "version": "3"}]
    app = room.make_bot()
    app.command("ping", "Answer")(nothing)

    async with room.running(app):
        await fake_discord.until(lambda: len(room.api.commands) == 2)
        await app.upload_commands()

    assert [one["name"] for one in room.api.commands] == ["ping", "launch"]
    assert room.api.commands[1] == launch
    assert "were not uploaded" not in caplog.text


async def test_a_failed_upload_is_loud_and_the_bot_goes_on(
    room, ada, caplog
) -> None:
    app = room.make_bot()
    app.command("ping", "Answer")(nothing)
    room.api.pass_next()  # The bot asks first if it may start.
    room.api.refuse_next(400, 50035, "Invalid Form Body")

    async with room.running(app):
        await fake_discord.until(lambda: "were not uploaded" in caplog.text)
        await settle(app, room, ada)
        await app.upload_commands()

    assert "Invalid Form Body" in caplog.text
    assert bot_room.TOKEN not in caplog.text
    assert room.uploads() == [["ping"], ["ping"]]


async def test_plugins_upload_only_a_list_that_has_changed(room, ada) -> None:
    app = room.make_bot()
    app.command("ping", "Answer")(nothing)

    async with room.running(app):
        await fake_discord.until(lambda: len(room.uploads()) == 1)
        await app.plugins.load(bot_room.Noted("without a command", []))
        await settle(app, room, ada)
        assert len(room.uploads()) == 1
        await app.plugins.load(with_command("roll"))
        await fake_discord.until(lambda: len(room.uploads()) == 2)
        await app.plugins.unload("plugin-roll")
        await fake_discord.until(lambda: len(room.uploads()) == 3)

    assert room.uploads() == [["ping"], ["ping", "roll"], ["ping"]]


async def test_a_reload_uploads_only_a_changed_command(
    room, ada, tmp_path, monkeypatch
) -> None:
    with plugin_room.opened_folder(tmp_path, monkeypatch) as folder:
        folder.write("plugins.dice", PLUGIN.format(name="roll"))
        app = room.make_bot()
        app.command("ping", "Answer")(nothing)

        async def prepare() -> None:
            await app.plugins.load_folder("my_bot.plugins")

        async with room.running(app, prepare):
            await fake_discord.until(room.uploads)
            await app.plugins.reload("dice")
            await settle(app, room, ada)
            assert len(room.uploads()) == 1
            folder.write("plugins.dice", PLUGIN.format(name="throw"))
            await app.plugins.reload("dice")
            await fake_discord.until(lambda: len(room.uploads()) == 2)

    # Discord never sees the moment between the two versions.
    assert room.uploads() == [["ping", "roll"], ["ping", "throw"]]


async def test_the_end_of_the_bot_leaves_the_commands_at_discord(
    room,
) -> None:
    app = room.make_bot()

    async def prepare() -> None:
        await app.plugins.load(with_command("roll"))
        await app.plugins.load(with_command("ping"))

    async with room.running(app, prepare):
        await fake_discord.until(room.uploads)

    assert app.plugins.loaded == {}
    assert room.uploads() == [["roll", "ping"]]


async def test_a_command_that_comes_later_appears_and_goes_again(
    room,
) -> None:
    app = room.make_bot()

    async with room.running(app):
        remove = app.add(commands.command("late", "Answer")(nothing))
        await fake_discord.until(lambda: len(room.uploads()) == 1)
        remove()
        await fake_discord.until(lambda: len(room.uploads()) == 2)

    assert room.uploads() == [["late"], []]


async def test_a_change_during_an_upload_is_uploaded_after_it(room) -> None:
    app = room.make_bot()
    app.command("ping", "Answer")(nothing)
    room.api.pass_next()  # The bot asks first if it may start.
    room.api.lag_next(0.1, after=True)

    async with room.running(app):
        await fake_discord.until(room.uploads)
        app.command("late", "Answer")(nothing)
        await fake_discord.until(lambda: len(room.uploads()) == 2)

    assert room.uploads() == [["ping"], ["ping", "late"]]


async def test_an_upload_that_had_to_wait_takes_the_newest_commands(
    room, ada
) -> None:
    app = room.make_bot()
    app.command("ping", "Answer")(nothing)
    room.api.pass_next()  # The bot asks first if it may start.
    room.api.lag_next(0.1, after=True)

    async with room.running(app):
        await fake_discord.until(room.uploads)
        by_hand = asyncio.create_task(app.upload_commands())
        await asyncio.sleep(0)  # Now it waits for its turn.
        app.command("late", "Answer")(nothing)
        await by_hand
        await settle(app, room, ada)

    assert room.uploads() == [["ping"], ["ping", "late"]]


async def test_a_command_that_went_straight_into_the_registry_appears(
    room,
) -> None:
    app = room.make_bot()
    app.commands.add(commands.command("ping", "Answer")(nothing))

    async with room.running(app):
        await fake_discord.until(room.uploads)

    assert room.uploads() == [["ping"]]


async def test_the_upload_can_be_off(room, ada) -> None:
    app = room.make_bot(upload_commands=False)
    app.command("ping", "Answer")(nothing)

    async with room.running(app):
        await app.plugins.load(with_command("roll"))
        await settle(app, room, ada)
        assert room.uploads() == []
        await app.upload_commands()

    assert room.uploads() == [["ping", "roll"]]


async def test_an_upload_before_the_bot_is_connected_is_a_loud_mistake(
    room,
) -> None:
    app = room.make_bot()

    with pytest.raises(errors.NotConnectedError, match="Ready"):
        await app.upload_commands()


async def test_a_list_that_discord_would_refuse_is_not_uploaded(
    room, ada, caplog
) -> None:
    app = room.make_bot()
    many = commands.Group("many", "Many commands")
    many.command("one", "Answer")(nothing)
    app.add(many)

    async with room.running(app):
        await fake_discord.until(room.uploads)
        for part in range(4):
            inner = commands.Group(f"part{part}", "Some of them")
            many.add(inner)
            for number in range(25):
                inner.command(f"command{number}", "x" * 100)(nothing)
        with caplog.at_level(logging.ERROR):
            app.command("ping", "Answer")(nothing)
            await settle(app, room, ada)

    assert "8000" in caplog.text
    assert len(room.uploads()) == 1
