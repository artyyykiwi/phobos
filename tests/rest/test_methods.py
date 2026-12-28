"""What people can rely on when they use a method for one of the calls."""

import base64
from collections.abc import AsyncIterator
import datetime
import inspect
import typing
from typing import Any
import urllib.parse

import msgspec
import pytest

from fake_discord import rest as fake_rest
from phobos import errors
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import restful

PNG = b"\x89PNG\r\n\x1a\n and more"
USER = {"id": "6", "username": "ada"}
TOKEN = "the-token-of-a-webhook"


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        yield client


# What people give.


async def test_a_reason_arrives_with_its_umlauts(discord, rest) -> None:
    await rest.create_guild_ban(1, 6, reason="Störung für alle 🛑")
    await rest.create_guild_ban(1, 6)

    first, second = (call.headers for call in discord.calls)
    reason = first["X-Audit-Log-Reason"]
    assert reason.isascii()
    assert urllib.parse.unquote(reason) == "Störung für alle 🛑"
    assert "X-Audit-Log-Reason" not in second


def test_a_reason_exists_only_where_discord_keeps_it() -> None:
    for name, expected in {
        "create_guild_ban": True,
        "modify_channel": True,
        "start_thread": True,
        # The documentation says nothing about the header here.
        "delete_guild_scheduled_event": False,
        "modify_guild_incident_actions": False,
        "modify_current_user": False,
    }.items():
        parameters = inspect.signature(getattr(restful.RESTClient, name))
        assert ("reason" in parameters.parameters) == expected, name


async def test_none_deletes_and_nothing_leaves_it_as_it_is(
    discord, rest
) -> None:
    discord.reply_next(*[{"user": USER}] * 3)

    await rest.modify_guild_member(1, 6, nick=None)
    await rest.modify_guild_member(1, 6, mute=False)
    await rest.modify_guild_member(1, 6)

    assert [call.json for call in discord.calls] == [
        {"nick": None},
        {"mute": False},
        {},
    ]


@pytest.mark.parametrize(
    ("data", "kind"),
    [
        (PNG, "image/png"),
        (b"\xff\xd8\xff\xe0 and more", "image/jpeg"),
        (b"GIF89a and more", "image/gif"),
        (b"RIFF\x0a\0\0\0WEBPVP8 ", "image/webp"),
        (b"\0\0\0\x1cftypavif and more", "image/avif"),
        (b"\0\0\0\x1cftypavis and more", "image/avif"),
    ],
)
async def test_a_picture_arrives_with_its_kind(
    discord, rest, data: bytes, kind: str
) -> None:
    discord.reply_next({"id": "7", "name": "cat"})

    await rest.create_guild_emoji(1, name="cat", image=data)

    address = discord.calls[0].json["image"]
    start, _, text = address.partition(",")
    assert start == f"data:{kind};base64"
    assert base64.b64decode(text) == data


@pytest.mark.parametrize(
    ("data", "kind"),
    [
        (b"OggS and more", "audio/ogg"),
        (b"ID3 and more", "audio/mpeg"),
        # Without a title, an MP3 starts with a sound. The second byte
        # depends on its version.
        (b"\xff\xfa and more", "audio/mpeg"),
        (b"\xff\xfb and more", "audio/mpeg"),
        (b"\xff\xf3 and more", "audio/mpeg"),
        (b"\xff\xe3 and more", "audio/mpeg"),
    ],
)
async def test_a_sound_arrives_with_its_kind(
    discord, rest, data: bytes, kind: str
) -> None:
    discord.reply_next({"sound_id": "7", "name": "quack"})

    await rest.create_guild_soundboard_sound(1, name="quack", sound=data)

    address = discord.calls[0].json["sound"]
    start, _, text = address.partition(",")
    assert start == f"data:{kind};base64"
    assert base64.b64decode(text) == data


async def test_a_wrong_file_raises_before_anything_is_sent(
    discord, rest
) -> None:
    for picture in (b"<svg/>", b"RIFF\x0a\0\0\0WAVEfmt ", b"\xff\xfb"):
        with pytest.raises(ValueError, match="not a PNG, JPEG, GIF, WebP"):
            await rest.modify_current_user(avatar=picture)
    for sound in (PNG, b"\xff\xd8\xff", b"\xff\xfex"):
        with pytest.raises(ValueError, match="not an MP3 or Ogg"):
            await rest.create_guild_soundboard_sound(1, name="x", sound=sound)

    assert discord.calls == []


async def test_none_removes_a_picture(discord, rest) -> None:
    discord.reply_next(USER)

    await rest.modify_current_user(avatar=None)

    assert discord.calls[0].json == {"avatar": None}


async def test_a_file_travels_with_the_other_fields_of_its_form(
    discord, rest
) -> None:
    discord.reply_next({"id": "7", "name": "wave", "tags": "wave"})

    await rest.create_guild_sticker(
        1,
        name="Grüße",
        description="Says hello",
        tags="wave",
        file=layouts.File(name="wave.png", data=PNG),
        reason="new",
    )

    (call,) = discord.calls
    # Discord does not read `payload_json` in this call.
    assert call.fields == {
        "name": "Grüße",
        "description": "Says hello",
        "tags": "wave",
    }
    assert call.files["file"].filename == "wave.png"
    assert call.files["file"].data == PNG
    assert call.headers["X-Audit-Log-Reason"] == "new"


LOTTIE = b'{"v": "5.5.2", "layers": []}'


@pytest.mark.parametrize("data", [PNG, b"GIF89a and more", LOTTIE])
async def test_a_sticker_says_what_it_is(discord, rest, data: bytes) -> None:
    """Discord looks into the files of a message, but not into this."""
    discord.reply_next(*[{"id": "7", "name": "wave"}] * 2)
    options = {"name": "Hello", "description": "Says hello", "tags": "wave"}

    # What the name says does not count.
    file = layouts.File(name="wave.txt", data=data)
    await rest.create_guild_sticker(1, **options, file=file)
    plain = layouts.File(name="wave.png", data=b"nothing that Discord knows")
    with pytest.raises(errors.HTTPError, match="Invalid Asset"):
        await rest.create_guild_sticker(1, **options, file=plain)


@pytest.mark.parametrize(
    ("data", "kind"),
    [
        (PNG, "image/png"),
        (LOTTIE, "application/json"),
        (b'\n{\n  "v": "5.5.2"\n}\n', "application/json"),
        (b"nothing that anybody knows", "application/octet-stream"),
        (rb"{\rtf1 and more}", "application/octet-stream"),
        (b"", "application/octet-stream"),
    ],
)
async def test_every_file_says_what_it_is(
    discord, rest, data: bytes, kind: str
) -> None:
    await rest.send(20, files=[layouts.File(name="wave.txt", data=data)])

    assert discord.calls[0].files["files[0]"].content_type == kind


async def test_fields_need_no_file_to_make_a_form(discord, rest) -> None:
    discord.reply_next(None)

    await rest.request("POST", "/new", fields={"name": "Grüße"})

    (call,) = discord.calls
    assert call.is_form
    assert call.fields == {"name": "Grüße"}


async def test_a_time_needs_a_time_zone(discord, rest) -> None:
    noon = datetime.datetime(2030, 1, 1, 12)

    with pytest.raises(ValueError, match="`communication_disabled_until`"):
        await rest.modify_guild_member(1, 6, communication_disabled_until=noon)
    with pytest.raises(ValueError, match="`before` has no time zone"):
        await rest.get_channel_pins(5, before=noon)
    with pytest.raises(ValueError, match="`recurrence_rule` has no time zone"):
        await rest.modify_guild_scheduled_event(
            1, 7, recurrence_rule=models.RecurrenceRule(start=noon)
        )

    assert discord.calls == []


async def test_an_empty_filter_does_not_find_everything(discord, rest) -> None:
    """An address has no empty lists, so this one would just be gone."""
    with pytest.raises(ValueError, match="`channel_id` is an empty list"):
        await rest.search_guild_messages(1, content="x", channel_id=[])
    with pytest.raises(ValueError, match="`sku_ids` is an empty list"):
        await rest.list_entitlements(3, sku_ids=())
    with pytest.raises(ValueError, match="`has` is an empty list"):
        await rest.request("GET", "/new", query={"has": []})
    assert discord.calls == []

    discord.reply_next([])
    assert await rest.search_guild_members(1, query="") == []


async def test_an_id_that_is_text_cannot_reach_another_call(
    discord, rest
) -> None:
    text: Any = "5/messages/9"

    for call in (
        rest.delete_channel(text),
        rest.show_typing(text),
        rest.create_guild_ban(1, text),
    ):
        with pytest.raises(ValueError, match="this is a text"):
            await call

    assert discord.calls == []


async def test_a_strange_name_cannot_reach_another_call(discord, rest) -> None:
    discord.reply_next([], {"code": "x"})

    await rest.get_reactions(5, 9, "a/b?c=1")
    await rest.get_invite("a/../b")

    reactions, invite = (call.raw_path for call in discord.calls)
    assert reactions.endswith("/reactions/a%2Fb%3Fc=1")
    assert invite.endswith("/invites/a%2F..%2Fb")
    for name in ("", ".", ".."):
        with pytest.raises(ValueError, match="cannot be the name or code"):
            await rest.delete_invite(name)
    assert len(discord.calls) == 2


# What comes back.


async def test_an_empty_answer_is_none(discord, rest) -> None:
    discord.reply_next(None, None, {"guild_id": "1"})

    assert await rest.create_guild_ban(1, 6) is None
    assert await rest.get_guild_new_member_welcome(1) is None
    welcome = await rest.get_guild_new_member_welcome(1)
    assert isinstance(welcome, models.GuildHomeSettings)


async def test_a_missing_thing_raises(discord, rest) -> None:
    discord.refuse_next(404, 10026, "Unknown Ban")

    with pytest.raises(errors.NotFoundError, match="Unknown Ban"):
        await rest.get_guild_ban(1, 6)


async def test_the_old_token_of_a_person_does_not_stop_the_bot(
    discord, rest
) -> None:
    discord.refuse_next(401, 50025, "Invalid OAuth2 access token")
    discord.reply_next({"id": "7", "name": "x"})

    with pytest.raises(errors.UnauthorizedError):
        await rest.add_guild_member(1, 6, access_token=models.Secret("old"))

    assert (await rest.get_guild(7)).id == 7


async def test_a_search_can_ask_people_to_wait(discord, rest) -> None:
    later = {
        "message": "Index not yet available. Try again later",
        "code": 110000,
        "documents_indexed": 0,
        "retry_after": 2,
    }
    discord.reply_next(later, {"total_results": 0, "messages": []})

    first = await rest.search_guild_messages(1, content="cat")
    second = await rest.search_guild_messages(1, content="cat")

    assert isinstance(first, models.SearchIndexNotReady)
    assert first.retry_after == 2
    assert isinstance(second, models.MessageSearchResults)


async def test_a_token_in_an_answer_stays_out_of_a_traceback(
    discord, rest
) -> None:
    # Some tools print the variables of each function that failed.
    discord.reply_next({"id": "7", "token": TOKEN, "channel_id": []})

    with pytest.raises(errors.DecodeError) as caught:
        await rest.create_webhook(5, name="x")

    assert TOKEN not in str(caught.value)
    frame = caught.tb
    while frame is not None:
        for name, value in frame.tb_frame.f_locals.items():
            if name != "discord":
                assert TOKEN not in repr(value), name
        frame = frame.tb_next


# Long lists.


def people(first: int, count: int) -> list[object]:
    return [
        {"user": {"id": str(number), "username": "x"}}
        for number in range(first, first + count)
    ]


def threads(*days: int, has_more: bool) -> object:
    """Threads that were put away on these days in December."""
    return {
        "threads": [
            {
                "id": str(day),
                "type": 11,
                "thread_metadata": {
                    "archived": True,
                    "archive_timestamp": f"2026-12-{day:02}T00:00:00+00:00",
                },
            }
            for day in days
        ],
        "has_more": has_more,
    }


async def test_a_long_list_comes_in_pages(discord, rest) -> None:
    discord.reply_next(people(1, 1000), people(1001, 5))

    found = [ban.user.id async for ban in rest.guild_bans(1)]

    assert found == list(range(1, 1006))
    assert [call.query for call in discord.calls] == [
        {"after": "0", "limit": "1000"},
        {"after": "1000", "limit": "1000"},
    ]


async def test_a_list_reads_only_what_the_loop_needs(discord, rest) -> None:
    discord.reply_next(people(1, 1000), people(1001, 500))

    found = [member async for member in rest.guild_members(1, most=1500)]

    assert len(found) == 1500
    limits = [call.query["limit"] for call in discord.calls]
    assert limits == ["1000", "500"]


async def test_old_threads_come_by_the_time_they_were_put_away(
    discord, rest
) -> None:
    discord.reply_next(
        threads(9, 8, has_more=True),
        threads(7, has_more=False),
        threads(9, 8, has_more=True),
    )

    walk = rest.public_archived_threads(5)
    assert [thread.id async for thread in walk] == [9, 8, 7]
    # Discord refuses a page with one thread, so it gets two.
    walk = rest.public_archived_threads(5, most=1)
    assert [thread.id async for thread in walk] == [9]

    first, second, third = (call.query for call in discord.calls)
    assert first == {"limit": "100"}
    assert second["before"] == "2026-12-08T00:00:00+00:00"
    assert third == {"limit": "2"}


async def test_a_list_without_a_place_to_go_on_raises(discord, rest) -> None:
    page = {"threads": [{"id": "9", "type": 11}], "has_more": True}
    discord.reply_next(page)

    with pytest.raises(errors.DecodeError, match="the next page starts"):
        async for _ in rest.public_archived_threads(5):
            pass


async def test_a_page_that_comes_again_does_not_come_forever(
    discord, rest
) -> None:
    discord.reply_next(*[threads(9, 8, has_more=True)] * 9)

    with pytest.raises(errors.DecodeError, match="the next page starts"):
        async for _ in rest.public_archived_threads(5):
            pass

    assert len(discord.calls) == 2


async def test_a_short_page_is_not_the_end_if_there_is_more(
    discord, rest
) -> None:
    discord.reply_next(*[threads(day, has_more=True) for day in (9, 8, 7, 6)])

    walk = rest.public_archived_threads(5, most=3)
    assert [thread.id async for thread in walk] == [9, 8, 7]
    # Discord refuses a page with one thread.
    limits = [call.query["limit"] for call in discord.calls]
    assert limits == ["3", "2", "2"]


async def test_an_empty_page_is_the_last_one(discord, rest) -> None:
    discord.reply_next({"items": [], "has_more": True})

    assert [pin async for pin in rest.channel_pins(5)] == []


async def test_the_audit_log_can_be_read_to_its_end(discord, rest) -> None:
    entries = [{"id": str(number)} for number in range(200, 100, -1)]
    discord.reply_next(
        {"audit_log_entries": entries}, {"audit_log_entries": []}
    )

    log = rest.guild_audit_log(1, user_id=6)
    assert len([entry async for entry in log]) == 100

    assert [call.query for call in discord.calls] == [
        {"user_id": "6", "limit": "100"},
        {"user_id": "6", "limit": "100", "before": "101"},
    ]


# Nothing pings by accident.


async def test_a_post_in_a_forum_pings_nobody_but_people(
    discord, rest
) -> None:
    text = "@everyone @here <@&5> <@6>"
    report = layouts.Message(
        content=text, files=[layouts.File(name="a.txt", data=b"data")]
    )

    post = await rest.start_forum_thread(
        5, "Plans", report, applied_tags=[7, 8], reason="weekly"
    )
    await rest.start_forum_thread(5, "Plans", text)

    assert discord.pings == ["users:6"] * 2
    assert post.name == "Plans"
    first, second = discord.calls
    assert first.path == "/channels/5/threads"
    assert first.headers["X-Audit-Log-Reason"] == "weekly"
    assert first.files["files[0]"].data == b"data"
    assert first.json["applied_tags"] == ["7", "8"]
    assert second.json.keys() == {"name", "message"}


async def test_a_bad_post_raises_before_anything_is_sent(
    discord, rest
) -> None:
    with pytest.raises(errors.InvalidMessageError):
        await rest.start_forum_thread(5, "Plans", "x" * 2001)

    assert discord.calls == []


async def test_a_thread_can_have_rules_from_the_start(discord, rest) -> None:
    await rest.start_thread(
        5,
        9,
        "Plans",
        auto_archive_duration=models.ThreadAutoArchiveDuration.ONE_HOUR,
        rate_limit_per_user=30,
        reason="weekly",
    )

    (call,) = discord.calls
    assert call.json == {
        "name": "Plans",
        "auto_archive_duration": 60,
        "rate_limit_per_user": 30,
    }
    assert call.headers["X-Audit-Log-Reason"] == "weekly"


async def test_a_stage_pings_everyone_only_if_somebody_wants_it(
    discord, rest
) -> None:
    stage = {"id": "7", "guild_id": "1", "channel_id": "5", "topic": "x"}
    discord.reply_next(stage, stage)

    await rest.create_stage_instance(channel_id=5, topic="x")
    await rest.create_stage_instance(
        channel_id=5, topic="x", send_start_notification=True
    )

    quiet, loud = (call.json for call in discord.calls)
    assert "send_start_notification" not in quiet
    assert loud["send_start_notification"] is True


def test_only_methods_with_safe_mentions_take_a_message() -> None:
    """Messages must go through `layouts`, which names who gets a ping."""
    takes_text = set()
    for name, method in inspect.getmembers(restful.RESTClient, callable):
        if name.startswith("_") or name == "request":
            continue
        hints = typing.get_type_hints(method)
        for hint in {**hints, "return": None}.values():
            if "layouts.messages.Message" in str(
                getattr(hint, "__value__", hint)
            ):
                takes_text.add(name)
        for option in ("embeds", "components", "allowed_mentions"):
            assert option not in hints, name
        for option in ("tts", "parts"):
            assert option not in hints or name in takes_text

    assert takes_text == {
        "create_answer",
        "edit_answer",
        "edit_message",
        "send",
        "send_follow_up",
        "send_message",
        "start_forum_thread",
    }


# What Discord wants in another form than it sends.


async def test_questions_can_be_read_and_sent_again(discord, rest) -> None:
    emoji = {"id": "9", "name": "cat", "animated": True}
    prompt = {
        "id": "1",
        "type": 0,
        "title": "Which pets?",
        "single_select": True,
        "required": False,
        "in_onboarding": True,
        "options": [
            {
                "id": "2",
                "title": "Cats",
                "description": None,
                "channel_ids": ["5"],
                "role_ids": [],
                "emoji": emoji,
            },
            {
                "id": "3",
                "title": "None",
                "channel_ids": [],
                "role_ids": ["8"],
                "emoji": {"id": None, "name": None, "animated": False},
            },
        ],
    }
    answer = {"guild_id": "1", "prompts": [prompt], "enabled": True}
    discord.reply_next(answer, answer)

    onboarding = await rest.get_guild_onboarding(1)
    await rest.modify_guild_onboarding(1, prompts=onboarding.prompts)

    (sent,) = discord.calls[1].json["prompts"]
    cats, nothing = sent["options"]
    assert "emoji" not in cats
    assert (cats["emoji_id"], cats["emoji_name"]) == ("9", "cat")
    assert cats["emoji_animated"] is True
    assert cats["channel_ids"] == ["5"]
    assert nothing["emoji_id"] is None
    assert sent["single_select"] is True


async def test_an_answer_can_get_another_emoji(discord, rest) -> None:
    discord.reply_next({"guild_id": "1"})
    old = models.PartialEmoji(id=models.Snowflake(9), name="cat")
    answer = models.OnboardingPromptOption(
        id=models.Snowflake(2), title="Dogs", emoji=old, emoji_name="🐕"
    )
    prompt = models.OnboardingPrompt(
        id=models.Snowflake(1), title="Which pets?", options=(answer,)
    )

    await rest.modify_guild_onboarding(1, prompts=[prompt])

    ((sent,),) = [one["options"] for one in discord.calls[0].json["prompts"]]
    assert (sent["emoji_id"], sent["emoji_name"]) == (None, "🐕")


async def test_a_private_channel_needs_only_plain_numbers(
    discord, rest
) -> None:
    discord.reply_next({"id": "7", "type": 0})
    see = permissions.Permissions.VIEW_CHANNEL

    await rest.create_guild_channel(
        1,
        name="secret",
        permission_overwrites=[
            models.PermissionOverwrite.for_role(1, deny=see),
            models.PermissionOverwrite.for_member(6, allow=see),
        ],
    )

    assert discord.calls[0].json["permission_overwrites"] == [
        {"id": "1", "type": 0, "allow": "0", "deny": "1024"},
        {"id": "6", "type": 1, "allow": "1024", "deny": "0"},
    ]


async def test_plain_numbers_work_as_ids_in_a_list(discord, rest) -> None:
    discord.reply_next(None, [])

    await rest.modify_guild_channel_positions(
        1,
        positions=[
            restful.ChannelPosition(id=5, position=0),
            restful.ChannelPosition(id=6, parent_id=None),
            restful.ChannelPosition(id=7, parent_id=5),
        ],
    )
    await rest.modify_guild_role_positions(
        1, positions=[restful.RolePosition(id=8, position=2)]
    )

    channels, roles = (call.json for call in discord.calls)
    assert channels == [
        {"id": "5", "position": 0},
        {"id": "6", "parent_id": None},
        {"id": "7", "parent_id": "5"},
    ]
    assert roles == [{"id": "8", "position": 2}]


@pytest.mark.parametrize(
    ("details", "expected"),
    [
        (
            {"keyword_filter": ("spam",)},
            {
                "keyword_filter": ["spam"],
                "regex_patterns": [],
                "allow_list": [],
            },
        ),
        (
            {"regex_patterns": ("x+",), "allow_list": ("xx",)},
            {
                "keyword_filter": [],
                "regex_patterns": ["x+"],
                "allow_list": ["xx"],
            },
        ),
        (
            {"presets": (models.AutoModerationKeywordPresetType.SLURS,)},
            {"presets": [3], "allow_list": []},
        ),
        (
            {"mention_total_limit": 5},
            {
                "mention_total_limit": 5,
                "mention_raid_protection_enabled": False,
            },
        ),
        (
            {"mention_raid_protection_enabled": True},
            {"mention_raid_protection_enabled": True},
        ),
        ({}, {}),
        # This fits no kind, so Discord must see it and say so.
        (
            {"mention_total_limit": 0, "allow_list": ("xx",)},
            {
                "mention_total_limit": 0,
                "mention_raid_protection_enabled": False,
                "allow_list": ["xx"],
            },
        ),
    ],
)
async def test_a_rule_names_only_what_its_kind_has(
    discord, rest, details: dict[str, Any], expected: object
) -> None:
    discord.reply_next({"id": "7"})
    metadata = models.AutoModerationTriggerMetadata(**details)

    await rest.modify_auto_moderation_rule(1, 7, trigger_metadata=metadata)

    assert discord.calls[0].json == {"trigger_metadata": expected}


async def test_an_action_has_only_its_own_details(discord, rest) -> None:
    discord.reply_next({"id": "7"})

    await rest.create_auto_moderation_rule(
        1,
        name="Bad words",
        event_type=models.AutoModerationEventType.MESSAGE_SEND,
        trigger_type=models.AutoModerationTriggerType.KEYWORD,
        trigger_metadata=models.AutoModerationTriggerMetadata(
            keyword_filter=("spam",)
        ),
        actions=[
            models.AutoModerationAction(
                type=models.AutoModerationActionType.BLOCK_MESSAGE
            ),
            models.AutoModerationAction(
                type=models.AutoModerationActionType.TIMEOUT,
                metadata=models.AutoModerationActionMetadata(
                    duration_seconds=60
                ),
            ),
        ],
    )

    assert discord.calls[0].json["actions"] == [
        {"type": 1},
        {"type": 3, "metadata": {"duration_seconds": 60}},
    ]


# Calls that only the documentation has. For the others, see
# `test_rest_calls`.


async def test_the_shop_of_an_app_can_be_read(discord, rest) -> None:
    discord.reply_next([{"id": "7", "type": 5, "name": "Gold"}])

    (sku,) = await rest.list_skus(3)

    assert discord.calls[0].path == "/applications/3/skus"
    assert (sku.id, sku.name) == (7, "Gold")


async def test_a_game_can_tell_about_its_players(discord, rest) -> None:
    identity = {"provider_type": "NONE", "provider_issued_user_id": "ada#1"}
    discord.reply_next(
        {"identities": [identity]},
        {"identities": []},
        {"username": "Ada", "data": {"primary": {"total_wins": 3}}},
        {"username": "Ada"},
        None,
    )
    data = models.GameProfileData(
        primary=models.PrimaryGameProfileData(total_wins=3)
    )

    found = await rest.get_application_identities_by_user_id(6, 3)
    nobody = await rest.get_application_identities_by_external_id(
        3, "OIDC", "ada#1", provider_id="x"
    )
    profile = await rest.get_application_identity_profile(3, 6, "ada#1")
    await rest.update_application_identity_profile(
        3, 6, "ada#1", username="Ada", data=data
    )
    await rest.delete_application_identity(6, 3, "NONE", "ada#1")

    assert found.identities[0].provider_issued_user_id == "ada#1"
    assert nobody.identities == ()
    assert profile.username == "Ada"
    calls = [(call.method, call.raw_path) for call in discord.calls]
    start = "/api/v10/applications/3"
    assert calls == [
        ("GET", "/api/v10/users/6/application-identities/3"),
        (
            "GET",
            f"{start}/application-identities/OIDC/ada%231?provider_id=x",
        ),
        ("GET", f"{start}/users/6/identities/ada%231/profile"),
        ("PATCH", f"{start}/users/6/identities/ada%231/profile"),
        (
            "POST",
            "/api/v10/users/6/application-identities/3/NONE/ada%231/delete",
        ),
    ]
    # A null could mean something else than a field that is not there.
    assert discord.calls[3].json == {
        "username": "Ada",
        "data": {"primary": {"total_wins": 3}},
    }


async def test_options_that_only_the_documentation_has(discord, rest) -> None:
    discord.reply_next(
        {"code": "x"},
        {"id": "7", "type": 15},
        *[{"id": "8", "application_id": "3", "name": "x", "description": "x"}]
        * 4,
    )
    people = layouts.File(name="people.csv", data=b"6\n7\n")

    await rest.create_channel_invite(5, max_uses=2, target_users_file=people)
    await rest.create_guild_channel(
        1, name="Questions", flags=models.ChannelFlags.REQUIRE_TAG
    )
    await rest.create_global_application_command(
        3, name="x", description="x", nsfw=True
    )
    await rest.create_guild_application_command(
        3, 1, name="x", description="x", nsfw=True
    )
    await rest.edit_global_application_command(3, 8, nsfw=True)
    await rest.edit_guild_application_command(3, 1, 8, nsfw=False)

    invite, channel, *commands = discord.calls
    assert invite.json == {"max_uses": 2}
    assert invite.files["target_users_file"].data == people.data
    assert channel.json == {"name": "Questions", "flags": 16}
    sent = [call.json["nsfw"] for call in commands]
    assert sent == [True, True, True, False]


async def test_permissions_come_as_flags(discord, rest) -> None:
    discord.reply_next({"permissions": "8"}, {"permissions": "8"})

    in_channel = await rest.get_channel_role_permissions(5, 8)
    in_server = await rest.get_guild_member_permissions(1, 6)

    administrator = permissions.Permissions.ADMINISTRATOR
    assert in_channel is in_server is administrator


def test_an_option_that_nobody_gave_is_no_none() -> None:
    """An editor shows the difference, because the type says it."""
    method = restful.RESTClient.modify_guild_sticker
    hints = typing.get_type_hints(method)

    # A sticker can lose its description, but not its name.
    assert hints["description"] == restful.Maybe[str | None]
    assert hints["name"] == restful.Maybe[str]
    options = inspect.signature(method).parameters
    assert options["name"].default is msgspec.UNSET
