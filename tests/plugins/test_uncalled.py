"""A method that nobody would ever call is an error."""

import datetime

import pytest

from phobos import errors
from phobos import events
from phobos import listeners
from phobos import plugins
from phobos import tasks


class Base(plugins.Plugin):
    name = "some"


def make_plugin(name: str) -> plugins.Plugin:
    """Returns a plugin with one unmarked method of this name."""

    async def method(self, event) -> None: ...

    return type("Greeter", (Base,), {name: method})()


@pytest.mark.parametrize(
    ("name", "event"),
    [
        ("on_message", "MessageCreate"),
        ("on_message_create", "MessageCreate"),
        ("on_message_edit", "MessageUpdate"),
        ("on_raw_message_delete", "MessageDelete"),
        ("on_member_join", "GuildMemberAdd"),
        ("on_member_remove", "GuildMemberRemove"),
        ("on_member_ban", "GuildBanAdd"),
        ("on_guild_join", "GuildCreate"),
        ("on_guild_remove", "GuildDelete"),
        ("on_raw_reaction_add", "MessageReactionAdd"),
        ("on_interaction", "InteractionCreate"),
    ],
)
async def test_a_method_with_a_name_of_an_event_needs_the_mark(
    room, name, event
) -> None:
    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.load(make_plugin(name))

    assert str(caught.value) == (
        f"Greeter.{name}: nobody calls it. Write "
        f"@listeners.listen(events.{event}) above it. If other code calls "
        "it, give it another name."
    )
    assert room.leftovers() == []


async def test_a_name_like_no_event_is_only_a_warning(room, caplog) -> None:
    """A button in the same file may call it."""
    await room.plugins.load(make_plugin("on_paid"))

    [record] = [each for each in caplog.records if "on_paid" in each.message]
    assert record.levelname == "WARNING"
    assert record.message == (
        "Greeter.on_paid: nothing in this class calls it. If it is for an "
        "event, write @listeners.listen() above it, and give its parameter "
        "the type of the event, such as events.MessageCreate."
    )


async def test_a_text_is_no_plugin_but_maybe_a_file(room) -> None:
    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.load("features.dice")

    assert str(caught.value) == (
        "'features.dice' is no plugin. Load an object, such as Reports(). "
        "For a file, write load_file(...)."
    )


@pytest.mark.parametrize(
    "name", ["on_unload", "on_close", "on_stop", "cog_unload"]
)
async def test_a_method_for_the_end_says_how_to_close(room, name) -> None:
    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.load(make_plugin(name))

    assert str(caught.value) == (
        f"Greeter.{name}: nobody calls it. Open what must close again in "
        "on_load, with await scope.enter(...). Then Phobos closes it when "
        "the plugin unloads."
    )


async def test_the_start_of_a_cog_has_another_name_here(room) -> None:
    with pytest.raises(errors.PluginError) as caught:
        await room.plugins.load(make_plugin("cog_load"))

    assert str(caught.value) == (
        "Greeter.cog_load: nobody calls it. Write "
        "async def on_load(self, scope) instead."
    )


async def test_what_somebody_calls_is_fine(room) -> None:
    """A mark, a call in the class, or a handler that it returns."""

    class Player(Base):
        def provide_handlers(self) -> list[listeners.Subscription]:
            return [
                *super().provide_handlers(),
                (events.MessageDelete, self.on_loss),
            ]

        async def on_load(self, scope) -> None:
            async def play() -> None:
                await self.on_song_end()

            scope.spawn(play())

        async def on_song_end(self) -> None: ...

        async def on_loss(self, event) -> None: ...

        @listeners.listen(events.MessageCreate)
        async def on_message(self, event) -> None: ...

        @tasks.every(datetime.timedelta(hours=1))
        async def on_hour(self) -> None: ...

    class Louder(Player):
        async def on_message(self, event) -> None: ...

        async def on_hour(self) -> None: ...

    for build in (Player, Louder):
        await room.plugins.load(build())
        await room.plugins.unload("some")


async def test_a_method_can_be_found_by_its_name_as_text(room, caplog) -> None:
    """`getattr(self, f"on_{word}")` is a call that Python can do."""

    class Game(Base):
        async def finish(self, word: str) -> None:
            await getattr(self, f"on_{word}")()

        async def on_win(self) -> None: ...

    class Shop(Base):
        doors = "on_fire"  # Only a method can call something.

        async def finish(self) -> None:
            name = "on_sale"
            await getattr(self, name)()

        async def on_sale(self) -> None: ...

    class Fire(Shop):
        def is_open(self, state: str) -> bool:
            return state == "on"

        async def on_fire(self) -> None: ...

    for build in (Game, Shop):
        await room.plugins.load(build())
        await room.plugins.unload("some")
    await room.plugins.load(Fire())
    assert "Fire.on_fire: nothing in this class calls it" in caplog.text
