"""Stickers and spoken text go out with a message."""

from collections.abc import AsyncIterator

import pytest

from fake_discord import rest as fake_rest
from phobos import errors
from phobos import layouts
from phobos import restful


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        yield client


async def test_a_message_can_bring_stickers(discord, rest) -> None:
    both = await rest.send(5, "Look", stickers=[70, 71, 72])
    alone = await rest.send(5, "", stickers=[70])

    assert [item.id for item in both.sticker_items] == [70, 71, 72]
    assert [item.id for item in alone.sticker_items] == [70]
    first, second = (call.json for call in discord.calls)
    assert first["sticker_ids"] == ["70", "71", "72"]
    assert "content" not in second


async def test_a_post_in_a_forum_can_bring_stickers(discord, rest) -> None:
    await rest.start_forum_thread(5, "Plans", "", stickers=[70])

    (call,) = discord.calls
    assert call.json["message"]["sticker_ids"] == ["70"]
    assert "sticker_ids" not in call.json


async def test_a_message_can_be_read_out_loud(discord, rest) -> None:
    loud = await rest.send(5, "Dinner!", tts=True)
    quiet = await rest.send(5, "Dinner!")

    assert (loud.tts, quiet.tts) == (True, False)
    # Nothing but what somebody asked for.
    assert not discord.calls[1].json.keys() & {"tts", "sticker_ids"}


@pytest.mark.parametrize(
    ("message", "stickers", "problem"),
    [
        ("Look", [1, 2, 3, 4], "stickers: 4, the limit is 3"),
        ("", [], "it is empty"),
        (layouts.layout(layouts.text("x")), [1], "a layout cannot"),
    ],
)
async def test_wrong_stickers_raise_before_anything_is_sent(
    discord, rest, message, stickers, problem
) -> None:
    with pytest.raises(errors.InvalidMessageError, match=problem):
        await rest.send(5, message, stickers=stickers)
    with pytest.raises(errors.InvalidMessageError, match=problem):
        await rest.start_forum_thread(5, "Plans", message, stickers=stickers)

    assert discord.calls == []


async def test_a_message_with_a_sticker_can_become_a_layout(
    discord, rest
) -> None:
    sent = await rest.send(5, "Look", stickers=[70])

    await sent.edit("Look again")
    assert "sticker_ids" not in discord.calls[-1].json
    assert discord.channels[5][-1]["sticker_items"]
    changed = await sent.edit(layouts.layout("Now a layout"))

    # Without this, Discord refuses the whole edit.
    assert discord.calls[-1].json["sticker_ids"] == []
    assert discord.channels[5][-1]["sticker_items"] == []
    assert changed.sticker_items == ()


async def test_only_a_message_of_the_bot_names_its_stickers(
    discord, rest
) -> None:
    async with restful.WebhookClient(discord.webhook_url) as hook:
        sent = await hook.send("Look")
        await hook.edit_message(sent.id, layouts.layout("Now a layout"))

    # A webhook sends no stickers, and its calls do not know the word.
    assert "sticker_ids" not in discord.calls[-1].json
