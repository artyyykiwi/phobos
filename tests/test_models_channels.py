"""Channels, threads, invites and webhooks, as Discord sends them."""

import datetime

import msgspec
import pytest

from phobos import models
from phobos import permissions

USER = {"id": "7", "username": "ann"}
MESSAGE = {"id": "50", "channel_id": "40", "author": USER, "content": "Hi"}


def read[T](value: object, kind: type[T]) -> T:
    return models.decode(msgspec.json.encode(value), kind)


def test_only_four_facts_of_a_hidden_channel_are_real() -> None:
    channel = read(
        {
            "id": "1",
            "type": 2,
            "position": 3,
            "parent_id": "9",
            "name": "___hidden___",
            "topic": None,
            "flags": 1 << 17,
            "permission_overwrites": [
                {"id": "100", "type": 0, "allow": "0", "deny": "1024"}
            ],
        },
        models.Channel,
    )

    assert channel.is_hidden
    assert (channel.id, channel.parent_id) == (1, 9)
    assert channel.type == models.ChannelType.GUILD_VOICE
    assert channel.position == 3


def test_other_flags_do_not_hide_a_channel() -> None:
    flags = models.ChannelFlags.PINNED | models.ChannelFlags.REQUIRE_TAG
    newer = 1 << 40

    channel = read({"id": "1", "flags": flags | newer}, models.Channel)

    assert not channel.is_hidden
    assert models.ChannelFlags.PINNED in channel.flags
    assert channel.flags & newer


@pytest.mark.parametrize(
    ("number", "is_thread"),
    [(0, False), (5, False), (10, True), (11, True), (12, True), (15, False)],
)
def test_every_kind_of_thread_is_a_thread(
    number: int, is_thread: bool
) -> None:
    # A deleted thread has no more fields than these, so nothing but the
    # type tells what it was.
    channel = read({"id": "1", "type": number}, models.Channel)

    assert channel.is_thread is is_thread


def test_a_type_from_tomorrow_is_not_a_thread() -> None:
    assert not read({"id": "1", "type": 250}, models.Channel).is_thread


def test_a_thread_does_not_claim_to_be_harmless() -> None:
    thread = read({"id": "1", "type": 11}, models.Channel)
    channel = read({"id": "2", "type": 0, "nsfw": False}, models.Channel)

    assert thread.nsfw is None
    assert channel.nsfw is False


def test_a_number_that_discord_leaves_out_is_not_zero() -> None:
    known = read(
        {"id": "1", "type": 2, "user_limit": 0, "bitrate": 64_000},
        models.Channel,
    )
    unknown = read({"id": "1", "type": 0}, models.Channel)

    assert known.user_limit == 0  # Everyone fits in.
    assert unknown.user_limit is None
    assert unknown.member_count is None
    assert unknown.rate_limit_per_user is None


def test_cameras_are_automatic_when_discord_says_nothing() -> None:
    quiet = read({"id": "1", "type": 2}, models.Channel)
    sharp = read(
        {"id": "1", "type": 2, "video_quality_mode": 2}, models.Channel
    )

    assert quiet.video_quality_mode == models.VideoQualityMode.AUTO
    assert sharp.video_quality_mode == models.VideoQualityMode.FULL


def test_an_exception_joins_with_other_rights() -> None:
    raw = {"id": "3", "type": 1, "allow": "1024", "deny": "2048"}

    overwrite = read(raw, models.PermissionOverwrite)

    assert overwrite.type == models.PermissionOverwriteType.MEMBER
    assert overwrite.allow == permissions.Permissions.VIEW_CHANNEL
    assert overwrite.deny == permissions.Permissions.SEND_MESSAGES
    assert msgspec.json.decode(models.encode(overwrite))["id"] == "3"


def test_a_forum_has_tags_and_a_first_emoji() -> None:
    forum = read(
        {
            "id": "1",
            "type": 15,
            "available_tags": [
                {
                    "id": "10",
                    "name": "Solved",
                    "moderated": True,
                    "emoji_id": None,
                    "emoji_name": "✅",
                },
                {
                    "id": "11",
                    "name": "Bug",
                    "moderated": False,
                    "emoji_id": "99",
                    "emoji_name": None,
                },
            ],
            "default_reaction_emoji": {"emoji_id": None, "emoji_name": "👍"},
            "default_sort_order": None,
            "default_forum_layout": 2,
            "default_tag_setting": "match_some",
            "default_auto_archive_duration": 1440,
        },
        models.Channel,
    )
    solved, bug = forum.available_tags

    assert solved.moderated
    assert (solved.emoji_id, solved.emoji_name) == (None, "✅")
    assert (bug.emoji_id, bug.emoji_name) == (99, None)
    assert forum.default_reaction_emoji is not None
    assert forum.default_reaction_emoji.emoji_name == "👍"
    assert forum.default_sort_order is None
    assert forum.default_forum_layout == models.ForumLayoutType.GALLERY_VIEW
    assert (
        forum.default_tag_setting == models.ThreadSearchTagSetting.MATCH_SOME
    )
    assert forum.default_auto_archive_duration == 1440


def test_a_thread_on_an_old_message_is_younger_than_its_id() -> None:
    thread = read(
        {
            "id": "175928847299117063",
            "type": 11,
            "thread_metadata": {
                "archived": False,
                "archive_timestamp": "2026-12-20T10:00:00+00:00",
                "auto_archive_duration": 60,
                "locked": False,
                "create_timestamp": "2026-12-20T10:00:00+00:00",
            },
        },
        models.Channel,
    )
    metadata = thread.thread_metadata

    assert metadata is not None
    assert metadata.create_timestamp is not None
    assert metadata.create_timestamp > thread.id.created_at
    assert metadata.auto_archive_duration == (
        models.ThreadAutoArchiveDuration.ONE_HOUR
    )
    assert metadata.invitable is None  # Only private threads have it.


def test_a_thread_from_before_2022_does_not_know_its_age() -> None:
    metadata = read({"create_timestamp": None}, models.ThreadMetadata)

    assert metadata.create_timestamp is None


def test_the_threads_of_a_new_connection_leave_out_both_ids() -> None:
    thread = read(
        {
            "id": "40",
            "type": 11,
            "member": {
                "join_timestamp": "2026-12-20T10:00:00+00:00",
                "flags": 1,
            },
        },
        models.Channel,
    )

    assert thread.member is not None
    assert (thread.member.id, thread.member.user_id) == (None, None)
    assert thread.member.join_timestamp == datetime.datetime(
        2026, 12, 20, 10, tzinfo=datetime.UTC
    )


@pytest.mark.parametrize(
    "presence", [None, {"user": {"id": "7"}, "status": "online"}]
)
def test_who_joins_a_thread_comes_with_a_person(presence: object) -> None:
    raw = {
        "id": "40",
        "user_id": "7",
        "member": {"user": USER, "roles": []},
        "presence": presence,
    }

    joined = read(raw, models.ThreadMember)

    assert (joined.id, joined.user_id) == (40, 7)
    assert joined.member is not None
    assert joined.member.user is not None
    assert joined.member.user.username == "ann"
    assert (joined.presence is None) is (presence is None)


def test_a_new_post_brings_its_first_message() -> None:
    raw = {"id": "40", "type": 11, "name": "Help", "message": MESSAGE}

    post = read(raw, models.CreatedThread)

    assert isinstance(post, models.Channel)
    assert post.is_thread
    assert post.message is not None
    assert post.message.content == "Hi"


def test_a_list_of_threads_knows_where_the_bot_is() -> None:
    raw = {
        "threads": [{"id": "40", "type": 11}, {"id": "41", "type": 12}],
        "members": [{"id": "41", "user_id": "7", "flags": 0}],
        "has_more": True,
        "first_messages": [MESSAGE],
        "total_results": 120,
    }

    active = read({"threads": [], "members": []}, models.ThreadList)
    found = read(raw, models.ThreadSearch)

    assert not active.has_more  # All of them come at once.
    assert found.has_more
    assert [thread.id for thread in found.threads] == [40, 41]
    assert found.members[0].id == 41
    assert found.first_messages[0].channel_id == 40
    assert found.total_results == 120


def test_an_invite_has_counts_only_if_you_ask() -> None:
    raw = {"type": 0, "code": "abc", "channel": {"id": "1", "name": "hall"}}
    counts = {"approximate_member_count": 0, "approximate_presence_count": 0}

    quiet = read(raw, models.Invite)
    counted = read(raw | counts, models.Invite)

    assert quiet.approximate_member_count is None
    assert quiet.approximate_presence_count is None
    assert counted.approximate_member_count == 0


def test_a_single_invite_does_not_say_how_it_is_used() -> None:
    quiet = read({"code": "abc", "expires_at": None}, models.Invite)
    listed = read(
        {
            "code": "abc",
            "uses": 0,
            "max_uses": 0,
            "max_age": 0,
            "temporary": False,
            "created_at": "2016-03-31T19:15:39.954000+00:00",
        },
        models.Invite,
    )

    assert (quiet.uses, quiet.max_uses, quiet.max_age) == (None, None, None)
    assert quiet.temporary is None
    assert (listed.uses, listed.max_uses, listed.max_age) == (0, 0, 0)
    assert listed.temporary is False


def test_an_invite_can_be_sent_to_people() -> None:
    invite = read({"code": "0vCdhLbwjZZTWZLD"}, models.Invite)

    assert invite.url == "https://discord.gg/0vCdhLbwjZZTWZLD"


@pytest.mark.parametrize(
    ("roles", "ids"), [(None, []), ([], []), ([{"id": "5"}], [5])]
)
def test_an_invite_can_give_roles(roles: object, ids: list[int]) -> None:
    invite = read({"code": "abc", "roles": roles}, models.Invite)

    assert [role.id for role in invite.roles or ()] == ids


def test_an_invite_of_a_friend_has_no_channel() -> None:
    raw = {"type": 2, "code": "abc", "channel": None, "friends_count": 4}

    invite = read(raw, models.Invite)

    assert invite.type == models.InviteType.FRIEND
    assert invite.channel is None
    assert invite.guild is None


def test_an_invite_for_a_guest_says_so() -> None:
    guest = read({"code": "abc", "flags": 1}, models.Invite)
    member = read({"code": "abc"}, models.Invite)

    assert models.GuildInviteFlags.IS_GUEST_INVITE in guest.flags
    assert not member.flags


def test_a_list_of_people_can_fail() -> None:
    job = read(
        {
            "status": 3,
            "total_users": 100,
            "processed_users": 41,
            "created_at": "2025-01-08T12:00:00.000000+00:00",
            "completed_at": None,
            "error_message": "Failed to parse CSV file",
        },
        models.InviteTargetUsersJob,
    )

    assert job.status == models.InviteTargetUsersJobStatus.FAILED
    assert job.completed_at is None
    assert job.error_message == "Failed to parse CSV file"


def test_a_webhook_never_shows_its_token() -> None:
    address = "https://discord.com/api/webhooks/5/s3cret"
    webhook = read(
        {"id": "5", "type": 1, "token": "s3cret", "url": address},
        models.Webhook,
    )

    assert webhook.token is not None
    assert webhook.url is not None
    assert webhook.token.reveal() == "s3cret"
    assert webhook.url.reveal() == address
    assert "s3cret" not in f"{webhook} {webhook!r}"


def test_a_webhook_of_discord_has_no_token() -> None:
    webhook = read(
        {
            "id": "5",
            "type": 2,
            "channel_id": "1",
            "guild_id": "2",
            "source_guild": {"id": "3", "name": "News", "icon": None},
            "source_channel": {"id": "4", "name": "announcements"},
        },
        models.Webhook,
    )

    assert webhook.type == models.WebhookType.CHANNEL_FOLLOWER
    assert webhook.token is None
    assert webhook.url is None
    assert webhook.source_guild is not None
    assert webhook.source_guild.name == "News"
    assert webhook.source_channel is not None
    assert webhook.source_channel.mention == "<#4>"


def test_the_webhook_of_an_app_belongs_to_no_channel() -> None:
    webhook = read(
        {
            "id": "658822586720976555",
            "type": 3,
            "name": "Clyde",
            "avatar": "689161dc90ac261d00f1608694ac6bfd",
            "channel_id": None,
            "guild_id": None,
            "application_id": "658822586720976555",
        },
        models.Webhook,
    )

    assert webhook.type == models.WebhookType.APPLICATION
    assert (webhook.channel_id, webhook.guild_id) == (None, None)
    assert webhook.token is None
    assert webhook.avatar_url == (
        "https://cdn.discordapp.com/avatars/658822586720976555"
        "/689161dc90ac261d00f1608694ac6bfd.png"
    )


def test_a_webhook_without_a_picture_has_no_address_for_it() -> None:
    assert read({"id": "5", "avatar": None}, models.Webhook).avatar_url is None
