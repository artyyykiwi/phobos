"""Emojis, stickers, sounds, and the pictures that Discord keeps."""

import msgspec
import pytest

from phobos import models


def read[T](value: object, kind: type[T]) -> T:
    return models.decode(msgspec.json.encode(value), kind)


@pytest.mark.parametrize(
    ("emoji", "text", "url"),
    [
        ({"id": None, "name": "🔥"}, "🔥", None),
        (
            {"id": "5", "name": "wave"},
            "<:wave:5>",
            "https://cdn.discordapp.com/emojis/5.webp",
        ),
        (
            {"id": "5", "name": "wave", "animated": True},
            "<a:wave:5>",
            "https://cdn.discordapp.com/emojis/5.webp?animated=true",
        ),
        (
            {"id": "5", "name": None},  # Someone deleted it.
            "<:_:5>",
            "https://cdn.discordapp.com/emojis/5.webp",
        ),
    ],
)
def test_an_emoji_can_be_written_and_shown(
    emoji: dict[str, object], text: str, url: str | None
) -> None:
    for kind in (models.PartialEmoji, models.Emoji):
        loaded = read(emoji, kind)

        assert loaded.mention == text
        assert loaded.url == url


@pytest.mark.parametrize(
    ("emoji", "sent"),
    [
        (models.PartialEmoji(name="🔥"), {"name": "🔥"}),
        (models.PartialEmoji(id=models.Snowflake(5)), {"id": "5"}),
        (
            models.PartialEmoji(
                id=models.Snowflake(5), name="wave", animated=True
            ),
            {"id": "5", "name": "wave", "animated": True},
        ),
    ],
)
def test_an_emoji_sends_only_what_it_has(
    emoji: models.PartialEmoji, sent: dict[str, object]
) -> None:
    button = models.Button(custom_id="yes", emoji=emoji)

    assert msgspec.json.decode(models.encode(emoji)) == sent
    assert msgspec.json.decode(models.encode(button))["emoji"] == sent


@pytest.mark.parametrize(
    "kind",
    [
        models.DefaultReaction,
        models.ForumTag,
        models.GuildTemplateChannelTag,
        models.SoundboardSound,
        models.WelcomeScreenChannel,
    ],
)
def test_two_fields_become_one_emoji(
    kind: type[
        models.DefaultReaction
        | models.ForumTag
        | models.GuildTemplateChannelTag
        | models.SoundboardSound
        | models.WelcomeScreenChannel
    ],
) -> None:
    ids = {"id": "1", "sound_id": "1"}

    normal = read({**ids, "emoji_id": None, "emoji_name": "🔥"}, kind)
    uploaded = read({**ids, "emoji_id": "77", "emoji_name": None}, kind)
    without = read({**ids, "emoji_id": None, "emoji_name": None}, kind)

    assert normal.emoji is not None
    assert normal.emoji.mention == "🔥"
    assert uploaded.emoji is not None
    assert uploaded.emoji.mention == "<:_:77>"
    assert without.emoji is None


@pytest.mark.parametrize(
    ("format_type", "url"),
    [
        (1, "https://cdn.discordapp.com/stickers/7.png"),
        (2, "https://cdn.discordapp.com/stickers/7.png"),
        (3, "https://cdn.discordapp.com/stickers/7.json"),
        (4, "https://media.discordapp.net/stickers/7.gif"),
        (99, "https://cdn.discordapp.com/stickers/7.png"),
    ],
)
def test_a_sticker_knows_where_its_file_is(format_type: int, url: str) -> None:
    raw = {"id": "7", "name": "Wave", "format_type": format_type}

    assert read(raw, models.StickerItem).url == url
    assert read(raw, models.Sticker).url == url


def test_a_pack_knows_its_stickers_and_its_banner() -> None:
    pack = read(
        {"id": "1", "banner_asset_id": "9", "stickers": [{"id": "7"}]},
        models.StickerPack,
    )

    assert pack.stickers == (models.Sticker(id=models.Snowflake(7)),)
    assert pack.banner_url == (
        "https://cdn.discordapp.com/app-assets/710982414301790216/store/9.png"
    )
    assert read({"id": "1"}, models.StickerPack).banner_url is None


def test_a_sound_knows_where_its_file_is() -> None:
    sound = read({"sound_id": "3", "name": "quack"}, models.SoundboardSound)

    assert sound.url == "https://cdn.discordapp.com/soundboard-sounds/3"
    assert sound.volume == 1.0


def test_a_picture_comes_in_other_sizes() -> None:
    still = "https://cdn.discordapp.com/emojis/5.webp"

    assert models.with_size(still, 64) == f"{still}?size=64"
    assert (
        models.with_size(f"{still}?animated=true", 4096)
        == f"{still}?animated=true&size=4096"
    )


@pytest.mark.parametrize("size", [0, 8, 100, 8192, -16])
def test_a_size_that_discord_does_not_have_is_refused(size: int) -> None:
    with pytest.raises(ValueError, match=f"size {size}"):
        models.with_size("https://cdn.discordapp.com/emojis/5.webp", size)
