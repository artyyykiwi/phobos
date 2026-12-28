"""What people write for a color, an emoji, a file or a reason."""

from collections.abc import AsyncIterator
import logging
import urllib.parse

import pytest

from fake_discord import rest as fake_rest
from phobos import models
from phobos import restful

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 8
RED = 0xE74C3C


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        yield client


@pytest.fixture
async def guild(discord, rest) -> models.Guild:
    return models.connect(models.Guild(id=models.Snowflake(20)), rest)


@pytest.fixture
async def role(rest) -> models.Role:
    role = models.Role(id=models.Snowflake(8))
    return models.connect(role, rest, guild_id=20)


# The color of a role.


def only(color: int) -> dict[str, int | None]:
    """Returns what Discord gets for a role with one color."""
    return {
        "primary_color": color,
        "secondary_color": None,
        "tertiary_color": None,
    }


async def test_a_new_role_takes_one_color(discord, rest, guild) -> None:
    discord.reply_next({"id": "8"}, {"id": "9"})

    await guild.create_role(name="Mods", color=RED)
    await rest.create_guild_role(20, name="Mods", color=0)

    first, second = discord.calls
    # Discord wants the new field. The old one is on its way out.
    assert first.json == {"name": "Mods", "colors": only(RED)}
    assert second.json == {"name": "Mods", "colors": only(0)}


async def test_a_role_changes_or_loses_its_color(discord, rest, role) -> None:
    discord.reply_next(*[{"id": "8"}] * 4)

    await role.edit(color=RED)
    await role.edit(color=None)
    await role.edit(name="x")
    await rest.modify_guild_role(20, 8, color=RED)

    assert [call.json for call in discord.calls] == [
        {"colors": only(RED)},
        {"colors": None},
        {"name": "x"},
        {"colors": only(RED)},
    ]


async def test_several_colors_still_work(discord, role) -> None:
    discord.reply_next({"id": "8"}, {"id": "8"})

    await role.edit(
        colors=models.RoleColors(primary_color=RED, secondary_color=5)
    )
    await role.edit(colors=None)

    first, second = discord.calls
    assert first.json["colors"]["secondary_color"] == 5
    assert second.json == {"colors": None}


@pytest.mark.parametrize(
    ("options", "advice"),
    [
        ({"color": "#E74C3C"}, "0xE74C3C"),
        ({"color": "red"}, "0xE74C3C"),
        ({"color": -1}, "up to 0xFFFFFF"),
        ({"color": 0x1000000}, "up to 0xFFFFFF"),
        ({"colors": RED}, "color=0xE74C3C"),
        ({"colors": "red"}, "color=0xE74C3C"),
        (
            {"color": RED, "colors": models.RoleColors(primary_color=RED)},
            "only one of color= and colors=",
        ),
        ({"color": None, "colors": None}, "only one of"),
    ],
)
async def test_a_wrong_color_is_named(
    options, advice, discord, guild, role
) -> None:
    for method in (guild.create_role, role.edit):
        with pytest.raises(ValueError, match=advice):
            await method(**options)

    assert discord.calls == []


# An emoji of a server.


@pytest.mark.parametrize(
    ("written", "sent"),
    [
        ("<:cat:123>", "cat:123"),
        ("<a:cat_2:123>", "cat_2:123"),
        ("cat:123", "cat:123"),
        ("👍", "👍"),
        # Not what Discord writes. So it goes there as it is.
        ("<:cat:123> ", "<:cat:123> "),
        ("x<:cat:123>", "x<:cat:123>"),
    ],
)
async def test_an_emoji_can_look_as_in_a_message(
    written, sent, discord, rest
) -> None:
    discord.reply_next(None, [], None, None, None)

    await rest.react(1, 2, written)
    assert [one async for one in rest.reactions(1, 2, written)] == []
    await rest.delete_own_reaction(1, 2, written)
    await rest.delete_user_reaction(1, 2, written, 3)
    await rest.delete_all_reactions_for_emoji(1, 2, written)

    assert len(discord.calls) == 5
    for call in discord.calls:
        place = call.raw_path.partition("/reactions/")[2].partition("/")[0]
        assert urllib.parse.unquote(place.partition("?")[0]) == sent


async def test_an_emoji_in_a_text_works_as_a_reaction(discord, rest) -> None:
    message = models.connect(
        models.Message(
            id=models.Snowflake(2),
            channel_id=models.Snowflake(1),
            author=models.User(id=models.Snowflake(7), username="ada"),
        ),
        rest,
    )
    cat = models.PartialEmoji(id=models.Snowflake(123), name="cat")

    await message.react(f"{cat}")
    await message.react(cat)

    assert discord.reactions == [(2, "cat:123")] * 2


# A file has bytes, and no address.


@pytest.mark.parametrize("wrong", ["https://example.com/a.png", 5, ["x"]])
async def test_a_picture_needs_its_bytes(wrong, discord, rest) -> None:
    with pytest.raises(ValueError, match=r"rest\.download") as caught:
        await rest.create_guild_emoji(20, name="cat", image=wrong)

    assert "read_bytes" in str(caught.value)
    assert "example.com" not in str(caught.value)
    assert discord.calls == []


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
async def test_all_kinds_of_bytes_are_a_picture(kind, discord, rest) -> None:
    discord.reply_next({"id": "1", "name": "cat"})

    await rest.create_guild_emoji(20, name="cat", image=kind(PNG))

    (call,) = discord.calls
    assert call.json["image"].startswith("data:image/png;base64,")


# The reason in the audit log.


def read_reason(discord) -> str:
    header = discord.calls[-1].headers["X-Audit-Log-Reason"]
    return urllib.parse.unquote(header)


@pytest.mark.parametrize("letter", ["a", "ä", "🛑"])
async def test_a_reason_that_is_too_long_is_cut(
    letter, discord, rest, caplog
) -> None:
    caplog.set_level(logging.INFO, logger="phobos")

    await rest.create_guild_ban(1, 6, reason=letter * 513)

    assert read_reason(discord) == letter * 512
    (line,) = caplog.records
    assert line.levelname == "WARNING"
    # A moderator has written this, and it is nobody else's business.
    assert letter * 3 not in line.getMessage()
    assert "513" in line.getMessage()
    assert "/guilds/1/bans/6" in line.getMessage()


async def test_a_reason_that_just_fits_stays(discord, rest, caplog) -> None:
    await rest.create_guild_ban(1, 6, reason="ä" * 512)

    assert read_reason(discord) == "ä" * 512
    assert caplog.records == []


@pytest.mark.parametrize("empty", ["", "  \n", None])
async def test_an_empty_reason_is_none(empty, discord, rest) -> None:
    await rest.create_guild_ban(1, 6, reason=empty)

    assert "X-Audit-Log-Reason" not in discord.calls[0].headers


async def test_a_call_that_is_tried_again_says_it_once(
    discord, rest, caplog, monkeypatch
) -> None:
    monkeypatch.setattr("phobos.restful.transport.PAUSES", (0, 0, 0))
    discord.fail_next()

    await rest.create_guild_ban(1, 6, reason="a" * 600)

    assert len(discord.calls) == 2
    lines = [r.getMessage() for r in caplog.records]
    assert len([line for line in lines if "characters" in line]) == 1
