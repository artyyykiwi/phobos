"""What a method does itself, before it makes a call."""

import datetime

import msgspec
import pytest

from models import samples
from phobos import errors
from phobos import models
from phobos import permissions


@pytest.mark.parametrize(
    ("target", "kind"),
    [
        (models.Role(id=5), models.PermissionOverwriteType.ROLE),
        (
            models.User(id=5, username="x"),
            models.PermissionOverwriteType.MEMBER,
        ),
        (
            models.Member(user=models.User(id=5, username="x")),
            models.PermissionOverwriteType.MEMBER,
        ),
    ],
    ids=["role", "user", "member"],
)
async def test_permissions_in_a_channel_need_no_word_about_the_target(
    target, kind, client
) -> None:
    channel = samples.build(models.Channel, client)

    await channel.set_permissions(target, allow=permissions.Permissions(8))

    name, *arguments, options = client.last
    assert name == "edit_channel_permissions"
    assert [*arguments, options.pop("type")] == [samples.CHANNEL, 5, kind]


async def test_an_id_alone_does_not_say_whose_permissions_change(
    client,
) -> None:
    channel = samples.build(models.Channel, client)

    with pytest.raises(ValueError, match="type="):
        await channel.set_permissions(5)
    await channel.set_permissions(5, type=models.PermissionOverwriteType.ROLE)

    assert len(client.calls) == 1


async def test_a_timeout_can_say_how_long_it_lasts(client) -> None:
    member = samples.build(models.Member, client)
    now = datetime.datetime.now(datetime.UTC)

    await member.timeout(datetime.timedelta(hours=1), reason="spam")

    *_, options = client.last
    end = options["communication_disabled_until"]
    assert datetime.timedelta(0) <= end - now - datetime.timedelta(hours=1)
    assert end - now < datetime.timedelta(hours=1, minutes=1)
    assert options["reason"] == "spam"


async def test_none_ends_a_timeout_and_a_talk(client) -> None:
    member = samples.build(models.Member, client)

    await member.timeout(None)
    assert client.calls[-1][2]["communication_disabled_until"] is None
    assert client.calls[-1][2]["channel_id"] is msgspec.UNSET
    await member.move_to(None)
    assert client.calls[-1][2]["channel_id"] is None


@pytest.mark.parametrize(
    ("emoji", "text"),
    [
        ("\N{THUMBS UP SIGN}", "\N{THUMBS UP SIGN}"),
        (models.PartialEmoji(name="\N{THUMBS UP SIGN}"), "\N{THUMBS UP SIGN}"),
        (models.PartialEmoji(id=5, name="wave"), "wave:5"),
        (models.Emoji(id=5, name="wave"), "wave:5"),
        # Discord sends no name for an emoji that is gone.
        (models.PartialEmoji(id=5), "_:5"),
    ],
)
async def test_a_reaction_takes_any_form_of_an_emoji(
    emoji, text, client
) -> None:
    message = samples.build(models.Message, client)

    await message.react(emoji)
    assert client.last == ("react", samples.CHANNEL, 15, text)


async def test_a_reaction_needs_an_emoji(client) -> None:
    message = samples.build(models.Message, client)

    with pytest.raises(ValueError, match="no name and no ID"):
        await message.react(models.PartialEmoji())


async def test_without_a_person_the_bot_takes_its_own_reaction_away(
    client,
) -> None:
    message = samples.build(models.Message, client)

    await message.remove_reaction("x")
    own = client.last
    await message.remove_reaction("x", 12)

    assert own[0] != client.last[0]
    assert own[1:] == (samples.CHANNEL, 15, "x")


async def test_one_emoji_or_all_of_them_go(client) -> None:
    message = samples.build(models.Message, client)

    await message.clear_reactions()
    assert client.last == ("delete_all_reactions", samples.CHANNEL, 15)
    await message.clear_reactions("x")
    assert client.last == (
        "delete_all_reactions_for_emoji",
        samples.CHANNEL,
        15,
        "x",
    )


async def test_a_sound_brings_its_own_server_with_it(client) -> None:
    channel = samples.build(models.Channel, client)
    sound = models.SoundboardSound(sound_id=5, name="x", guild_id=6)

    await channel.play_sound(sound)
    assert client.last[-1] == {"sound_id": 5, "source_guild_id": 6}
    await channel.play_sound(sound, source_guild_id=7)
    assert client.last[-1] == {"sound_id": 5, "source_guild_id": 7}
    await channel.play_sound(5)
    assert client.last[-1] == {"sound_id": 5}
    # Discord does not always repeat the server in the sound itself.
    unsaid = models.SoundboardSound(sound_id=5, name="x")
    await channel.play_sound(models.connect(unsaid, client, guild_id=8))
    assert client.last[-1] == {"sound_id": 5, "source_guild_id": 8}
    # And a sound from Discord has no server.
    await channel.play_sound(models.connect(unsaid, client))
    assert client.calls[-1][2]["source_guild_id"] is msgspec.UNSET


async def test_old_threads_are_public_or_private(client) -> None:
    channel = samples.build(models.Channel, client)

    assert [one async for one in channel.fetch_archived_threads()] == []
    public = client.last
    assert [
        one async for one in channel.fetch_archived_threads(private=True)
    ] == []

    assert "public" in public[0]
    assert "private" in client.last[0]


async def test_an_emoji_without_an_id_belongs_to_no_server(client) -> None:
    guild = samples.build(models.Guild, client)

    with pytest.raises(ValueError, match="normal emoji"):
        await guild.delete_emoji(models.PartialEmoji(name="x"))


async def test_a_list_can_mix_objects_and_ids(client) -> None:
    guild = samples.build(models.Guild, client)
    role = models.Role(id=5)

    await guild.prune(days=3, include_roles=[role, 6])

    assert client.last == (
        "begin_guild_prune",
        samples.SERVER,
        {"days": 3, "include_roles": [5, 6]},
    )


async def test_a_sticker_goes_out_as_an_object_or_an_id(client) -> None:
    sticker = models.StickerItem(id=7)
    channel = samples.build(models.Channel, client)
    message = samples.build(models.Message, client)

    await channel.send("", stickers=[sticker, 8], tts=True)
    await message.respond("", stickers=[sticker])
    await message.reply("", stickers=[8])
    await channel.create_post("Plans", "", stickers=[sticker])

    assert [options["stickers"] for _, _, options in client.calls] == [
        [7, 8],
        [7],
        [8],
        [7],
    ]
    assert [options.get("tts") for _, _, options in client.calls] == [
        True,
        False,
        False,
        None,
    ]


async def test_old_messages_can_start_at_a_message_an_id_or_a_time(
    client,
) -> None:
    channel = samples.build(models.Channel, client)
    message = samples.build(models.Message, client)
    now = datetime.datetime.now(datetime.UTC)

    for end in (message, 15, now, None):
        async for _ in channel.history(before=end, after=end):
            pytest.fail("There is no message.")
    await channel.fetch_messages_around(message, most=3)

    wanted = [message.id, 15, now, None]
    assert [call[2]["before"] for call in client.calls[:4]] == wanted
    assert [call[2]["after"] for call in client.calls[:4]] == wanted
    assert client.last == (
        "messages_around",
        samples.CHANNEL,
        message.id,
        {"most": 3},
    )


async def test_without_a_channel_a_stage_says_what_is_missing(client) -> None:
    raw = b'{"id": "17"}'
    stage = models.decode(raw, models.StageInstance, client=client)

    with pytest.raises(errors.NotConnectedError, match="`channel_id`"):
        await stage.delete()


async def test_a_member_and_a_message_lead_to_their_server(client) -> None:
    client.answer = guild = models.Guild(id=samples.SERVER)

    for kind in (models.Member, models.Message):
        assert await samples.build(kind, client).fetch_guild() is guild
        assert client.last == ("get_guild", samples.SERVER)


async def test_a_member_knows_the_id_of_the_person() -> None:
    member = models.Member(user=models.User(id=5, username="ada"))

    assert member.user_id == 5
    with pytest.raises(errors.NotConnectedError, match="without `user`"):
        _ = models.Member().user_id
