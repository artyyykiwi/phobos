"""The first lines of a bot are short, and their mistakes are loud."""

import math

import pytest

import fake_discord
from phobos import bot
from phobos import commands
from phobos import errors
from phobos import gateway
from phobos import intents
from phobos import interactions
from phobos import models
from phobos import permissions
from phobos import plugins
from phobos import sharding

SECRET = "s3cret"


@pytest.fixture(autouse=True)
def no_token(monkeypatch) -> None:
    """Removes the token of whoever runs the tests."""
    monkeypatch.delenv("DISCORD_TOKEN", raising=False)


def read_token(app: bot.Bot) -> str:
    """Returns the token with which the gateway would greet Discord."""
    identify = app.gateway._session.greeting
    return identify.token.reveal()


# The token


def test_a_token_that_is_left_out_comes_from_the_environment(
    monkeypatch,
) -> None:
    monkeypatch.setenv("DISCORD_TOKEN", SECRET)

    assert read_token(bot.Bot()) == SECRET
    assert read_token(bot.Bot("another")) == "another"


@pytest.mark.parametrize("wrong", [None, "", "  ", models.Secret("")])
def test_a_wrong_token_never_starts_the_bot_of_the_environment(
    monkeypatch, wrong
) -> None:
    monkeypatch.setenv("DISCORD_TOKEN", SECRET)

    with pytest.raises(ValueError, match="Check DISCORD_TOKEN"):
        bot.Bot(wrong)


@pytest.mark.parametrize("value", [None, ""])
def test_without_any_token_the_error_says_what_to_do(
    monkeypatch, value
) -> None:
    if value is not None:
        monkeypatch.setenv("DISCORD_TOKEN", value)

    with pytest.raises(ValueError) as caught:
        bot.Bot()

    assert str(caught.value) == (
        "The bot has no token. Set the environment variable DISCORD_TOKEN, "
        "or write bot.Bot(token). Phobos reads no file, but uv can: "
        "uv run --env-file .env bot.py"
    )


def test_a_broken_token_in_the_environment_is_not_shown(monkeypatch) -> None:
    monkeypatch.setenv("DISCORD_TOKEN", f"{SECRET} {SECRET}")

    with pytest.raises(ValueError, match="Check DISCORD_TOKEN") as caught:
        bot.Bot()

    assert SECRET not in str(caught.value)


@pytest.mark.parametrize("way", ["run", "start", "check"])
@pytest.mark.parametrize("token", [SECRET, models.Secret(SECRET)])
async def test_a_token_in_the_wrong_place_is_not_shown(way, token) -> None:
    app = bot.Bot("another")

    with pytest.raises(errors.StartError) as caught:
        if way == "run":
            app.run(token)
        else:
            await getattr(app, way)(token)

    assert "write it into bot.Bot(token)" in str(caught.value)
    assert SECRET not in str(caught.value)
    # Nothing has started, so the bot can still do it right.
    await app.check()


# The presence


def test_the_presence_is_part_of_the_greeting() -> None:
    app = bot.Bot("t", presence=gateway.playing("chess"))

    shown = app.gateway._session.presence
    assert [each.name for each in shown.activities] == ["chess"]


@pytest.mark.parametrize("wrong", ["chess", models.Status.IDLE])
def test_a_text_is_no_presence(wrong) -> None:
    with pytest.raises(ValueError, match=r"gateway\.playing\(\.\.\.\)"):
        bot.Bot("t", presence=wrong)


@pytest.mark.parametrize(
    ("client", "name"),
    [
        (
            gateway.GatewayClient("t", intents=intents.Intents.GUILDS),
            "GatewayClient",
        ),
        (
            sharding.ShardedGateway(
                "t", intents=intents.Intents.GUILDS, count=2
            ),
            "ShardedGateway",
        ),
    ],
)
def test_a_gateway_of_your_own_needs_the_presence_itself(client, name) -> None:
    with pytest.raises(ValueError) as caught:
        bot.Bot("t", gateway_client=client, presence=gateway.playing("chess"))

    assert f"{name}(..., presence=...)" in str(caught.value)


def test_intents_in_a_list_say_how_to_join_them() -> None:
    wanted = [intents.Intents.GUILDS, intents.Intents.MESSAGE_CONTENT]

    with pytest.raises(ValueError, match=r"Join several with \|"):
        bot.Bot("t", intents=wanted)


# What the bot knows of its line


async def test_the_bot_knows_how_its_line_is(room) -> None:
    app = room.make_bot()
    assert not app.is_connected
    assert math.isnan(app.latency)

    async with room.running(app):
        await fake_discord.until(lambda: app.is_connected)
        assert math.isnan(app.latency)
        await room.discord.connection.send(fake_discord.Opcode.HEARTBEAT)
        await fake_discord.until(lambda: not math.isnan(app.latency))
        assert app.latency == app.gateway.latency
        assert 0 <= app.latency < 5

    assert not app.is_connected


# Names


def test_a_file_of_commands_needs_one_import() -> None:
    assert bot.Context is plugins.Context is interactions.Context

    @commands.command()
    async def ping(context: bot.Context) -> None:
        """Answer."""

    @commands.command()
    async def pong(context: plugins.Context) -> None:
        """Answer."""

    assert ping.to_model().options == pong.to_model().options


# Groups


@pytest.mark.parametrize("home", ["bot", "plugin", "group"])
def test_everything_that_takes_commands_makes_groups(home) -> None:
    app = bot.Bot("t")
    holder = {
        "bot": app,
        "plugin": plugins.Plugin("songs"),
        "group": commands.Group("outer", "All of it"),
    }[home]
    added = []
    add = holder.add

    def note(command):
        added.append(command)
        return add(command)

    holder.add = note
    music = holder.group("music", "Songs", checks=[], hooks=[])

    @music.command()
    async def play(context: bot.Context) -> None:
        """Play a song."""

    assert isinstance(music, commands.Group)
    assert added == [music]
    assert [each.name for each in music.to_model().options] == ["play"]
    assert music.checks == []


async def test_a_group_of_the_bot_works(room) -> None:
    app = room.make_bot()
    order = []

    async def is_allowed(context: bot.Context) -> bool:
        order.append("check")
        return True

    music = app.group("music", "Songs", checks=[is_allowed])

    @music.command()
    async def play(context: bot.Context, song: str) -> None:
        """Play a song."""
        await context.respond(f"Now: {song}")

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await fake_discord.until(room.uploads)
        answer = await room.do(ada.use("music play", song="Clouds"))

    assert answer["message"]["content"] == "Now: Clouds"
    assert order == ["check"]
    assert room.uploads() == [["music"]]


async def test_a_group_of_the_bot_can_be_for_some_people_only(room) -> None:
    app = room.make_bot()
    ban = permissions.Permissions.BAN_MEMBERS
    staff = app.group("staff", "For the staff", needs=ban, guild_only=True)

    @staff.command()
    async def tidy(context: bot.Context) -> None:
        """Tidy up."""
        await context.respond("Tidy")

    model = staff.to_model()
    assert model.default_member_permissions == ban
    assert model.contexts == (models.InteractionContextType.GUILD,)
    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await fake_discord.until(room.uploads)
        answer = await room.do(ada.use("staff tidy"))

    assert "Tidy" not in answer["message"]["content"]


def test_a_wrong_group_raises_at_once() -> None:
    app = bot.Bot("t")
    app.group("music", "Songs")

    with pytest.raises(errors.CommandError, match="music"):
        app.group("music", "Other songs")
    with pytest.raises(errors.CommandError):
        app.group("Two Words", "Songs")
    with pytest.raises(TypeError, match="ephemeral"):
        app.group("private", "Songs", ephemeral=True)
