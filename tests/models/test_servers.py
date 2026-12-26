"""Servers, and everything that belongs to one."""

import datetime

import msgspec
import pytest

from phobos import errors
from phobos import events
from phobos import models


def read[T](value: object, kind: type[T]) -> T:
    return models.decode(msgspec.json.encode(value), kind)


# Pictures and links.


@pytest.mark.parametrize("kind", [models.Guild, models.GuildPreview])
def test_a_server_knows_where_its_pictures_are(
    kind: type[models.GuildPreview],
) -> None:
    server = read(
        {
            "id": "197038439483310086",
            "icon": "f64c482b807da4f539cff778d174971c",
            "splash": "75610b05a0dd09ec2c3c7df9f6975ea0",
            "discovery_splash": "10d1b0c0c7a0b0d1",
        },
        kind,
    )

    assert server.icon_url == (
        "https://cdn.discordapp.com/icons/197038439483310086/"
        "f64c482b807da4f539cff778d174971c.png"
    )
    assert server.splash_url == (
        "https://cdn.discordapp.com/splashes/197038439483310086/"
        "75610b05a0dd09ec2c3c7df9f6975ea0.png"
    )
    assert server.discovery_splash_url == (
        "https://cdn.discordapp.com/discovery-splashes/197038439483310086/"
        "10d1b0c0c7a0b0d1.png"
    )


def test_a_moving_icon_and_banner_stay_moving() -> None:
    guild = read(
        {"id": "1", "icon": "a_1269e74a", "banner": "a_5c3cb8d1"},
        models.Guild,
    )

    assert guild.icon_url == (
        "https://cdn.discordapp.com/icons/1/a_1269e74a.webp?animated=true"
    )
    assert guild.banner_url == (
        "https://cdn.discordapp.com/banners/1/a_5c3cb8d1.webp?animated=true"
    )


def test_an_event_knows_where_its_picture_is() -> None:
    planned = read({"id": "7", "image": "c0ffee"}, models.GuildScheduledEvent)

    assert planned.image_url == (
        "https://cdn.discordapp.com/guild-events/7/c0ffee.png"
    )
    assert read({"id": "7"}, models.GuildScheduledEvent).image_url is None


def test_a_server_can_have_its_own_link() -> None:
    guild = read({"id": "1", "vanity_url_code": "testers"}, models.Guild)
    link = read({"code": "testers", "uses": 12}, models.VanityURL)

    assert guild.vanity_url == "https://discord.gg/testers"
    assert link.url == guild.vanity_url


def test_a_server_without_its_own_link_has_no_address() -> None:
    guild = read({"id": "1", "vanity_url_code": None}, models.Guild)
    link = read({"code": None, "uses": 0}, models.VanityURL)

    assert guild.vanity_url is None
    assert link.url is None


def test_a_template_has_a_link() -> None:
    template = read(TEMPLATE, models.GuildTemplate)

    assert template.url == "https://discord.new/hgM48av5Q69A"


# What is the same thing.


@pytest.mark.parametrize(
    "kind",
    [
        models.Channel,
        models.ForumTag,
        models.Guild,
        models.GuildJoinRequest,
        models.GuildPreview,
        models.GuildScheduledEvent,
        models.GuildWidgetChannel,
        models.Integration,
        models.OnboardingPrompt,
        models.OnboardingPromptOption,
        models.Role,
        models.StageInstance,
        models.StickerItem,
        models.StickerPack,
        models.User,
        models.Webhook,
    ],
)
def test_a_thing_that_changed_is_still_the_same_thing(
    kind: type[msgspec.Struct],
) -> None:
    texts = ("name", "username", "title", "topic", "rejection_reason")
    before = read({"id": "1"}, kind)
    after = read({"id": "1"} | dict.fromkeys(texts, "new"), kind)
    another = read({"id": "2"}, kind)

    assert models.encode(before) != models.encode(after)
    assert before == after
    assert before != another
    assert {before, after, another} == {before, another}


def test_a_server_is_the_same_wherever_it_comes_from() -> None:
    raw = {"id": "1", "name": "Testers", "roles": [{"id": "5"}]}
    guild = read(raw, models.Guild)
    event = events.decode("GUILD_CREATE", msgspec.json.encode(raw))
    old_role = read({"id": "5", "position": 9}, models.Role)

    assert guild == event
    assert guild == read({"id": "1"}, models.GuildPreview)
    assert old_role in guild.roles


def test_a_server_is_not_its_first_channel_or_role() -> None:
    raw = {"id": "1"}  # All three have the same ID.
    guild = read(raw, models.Guild)
    channel = read(raw, models.Channel)
    role = read(raw, models.Role)

    assert len({guild, channel, role}) == 3


# What a missing field means.


def test_a_server_that_is_offline_claims_nothing() -> None:
    guild = read({"id": "1", "unavailable": True}, models.Guild)

    assert guild.unavailable
    for name in (
        "approximate_member_count",
        "premium_subscription_count",
        "premium_tier",
        "verification_level",
        "explicit_content_filter",
        "mfa_level",
        "nsfw_level",
        "nsfw",
        "widget_enabled",
        "premium_progress_bar_enabled",
        "owner",
        "permissions",
        "icon_url",
        "banner_url",
        "splash_url",
        "discovery_splash_url",
    ):
        assert getattr(guild, name) is None, name


def test_only_the_id_of_a_server_is_needed() -> None:
    with pytest.raises(errors.DecodeError, match="id"):
        read({"name": "Testers"}, models.Guild)


def test_a_feature_that_is_not_documented_is_kept() -> None:
    guild = read(
        {"id": "1", "features": ["COMMUNITY", "MORE_EMOJI"]}, models.Guild
    )

    assert models.GuildFeature.COMMUNITY in guild.features
    assert "MORE_EMOJI" in guild.features


def test_the_event_brings_what_is_inside_a_server() -> None:
    guild = events.decode(
        "GUILD_CREATE",
        msgspec.json.encode(
            {
                "id": "1",
                "joined_at": "2026-12-26T10:00:00+00:00",
                "large": False,
                "channels": [{"id": "2", "type": 13}],
                "threads": [{"id": "3", "type": 11, "parent_id": "2"}],
                "voice_states": [{"channel_id": "2", "user_id": "9"}],
                "stage_instances": [{"id": "4", "channel_id": "2"}],
                "guild_scheduled_events": [{"id": "5", "status": 2}],
                "soundboard_sounds": [{"sound_id": "6", "name": "quack"}],
            }
        ),
    )

    assert isinstance(guild, models.Guild)
    assert guild.joined_at == datetime.datetime(
        2026, 12, 26, 10, tzinfo=datetime.UTC
    )
    assert guild.large is False
    assert guild.channels[0].type == models.ChannelType.GUILD_STAGE_VOICE
    assert guild.threads[0].parent_id == 2
    assert guild.voice_states[0].channel_id == 2
    assert guild.stage_instances[0].channel_id == 2
    assert guild.guild_scheduled_events[0].status == (
        models.GuildScheduledEventStatus.ACTIVE
    )
    assert guild.soundboard_sounds[0].name == "quack"


def test_a_server_can_forbid_the_count_of_a_prune() -> None:
    assert read({"pruned": None}, models.GuildPrune).pruned is None
    assert read({"pruned": 0}, models.GuildPrune).pruned == 0


def test_a_widget_does_not_claim_what_it_does_not_know() -> None:
    widget = read(
        {
            "id": "1",
            "channels": [{"id": "2", "name": "music", "position": 1}],
            "members": [
                {
                    "id": "0",
                    "username": "a...",
                    "discriminator": "0000",
                    "avatar": None,
                    "status": "online",
                    "avatar_url": "https://cdn.discordapp.com/widget-avatars/x",
                }
            ],
        },
        models.GuildWidget,
    )

    assert not hasattr(widget.channels[0], "type")
    assert not isinstance(widget.members[0].id, models.Snowflake)
    assert widget.members[0].avatar_url.endswith("/x")


# Templates.

TEMPLATE = {
    "code": "hgM48av5Q69A",
    "serialized_source_guild": {
        "name": "Friends & Family",
        "roles": [{"id": 0, "name": "@everyone", "permissions": 104324689}],
        "channels": [
            {"id": 1, "name": "Text Channels", "type": 4, "parent_id": None},
            {"id": 2, "name": "general", "type": 0, "parent_id": 1},
        ],
        "system_channel_id": 2,
        "system_channel_flags": 5,
    },
}


def test_the_parts_of_a_template_find_each_other() -> None:
    copy = read(TEMPLATE, models.GuildTemplate).serialized_source_guild
    assert copy is not None
    category, general = copy.channels

    assert general.id == copy.system_channel_id
    assert general.parent_id == category.id
    assert copy.roles[0].id == 0
    assert copy.system_channel_flags == (
        models.SystemChannelFlags.SUPPRESS_JOIN_NOTIFICATIONS
        | models.SystemChannelFlags.SUPPRESS_GUILD_REMINDER_NOTIFICATIONS
    )


def test_a_template_may_leave_out_ids_and_tags() -> None:
    channel = read(
        {
            "id": None,
            "name": None,
            "position": None,
            "type": 15,
            "available_tags": [{"id": None, "name": "Bug"}],
        },
        models.GuildTemplateChannel,
    )
    assert channel.id is None
    assert channel.available_tags is not None
    assert channel.available_tags[0].name == "Bug"

    plain = read({"available_tags": None}, models.GuildTemplateChannel)
    assert plain.available_tags is None


# Events that a server plans.


def test_a_rule_speaks_words_in_python_and_letters_in_json() -> None:
    raw = {
        "start": "2026-12-23T18:00:00Z",
        "end": None,
        "frequency": 1,
        "interval": 1,
        "by_weekday": None,
        "by_n_weekday": [{"n": 4, "day": 2}],
        "by_month": None,
        "by_month_day": None,
        "by_year_day": None,
        "count": None,
    }

    rule = read(raw, models.RecurrenceRule)

    assert rule.by_weekday_of_month == (
        models.RecurrenceRuleWeekdayOfMonth(
            week=4, day=models.RecurrenceRuleWeekday.WEDNESDAY
        ),
    )
    assert msgspec.json.decode(models.encode(rule)) == raw


def test_the_days_of_a_rule_are_those_of_python() -> None:
    christmas = datetime.date(2026, 12, 25)

    assert models.RecurrenceRuleWeekday.FRIDAY == christmas.weekday()
    assert models.RecurrenceRuleMonth.DECEMBER == christmas.month


def test_the_answers_for_single_dates_are_found_by_their_id() -> None:
    count = read(
        {
            "guild_scheduled_event_count": 5,
            "guild_scheduled_event_exception_counts": {"77": 2},
        },
        models.GuildScheduledEventUserCount,
    )

    dates = count.guild_scheduled_event_exception_counts
    assert dates[models.Snowflake(77)] == 2


@pytest.mark.parametrize("metadata", [None, {}, {"location": "Berlin"}])
def test_only_an_event_outside_has_a_location(
    metadata: dict[str, str] | None,
) -> None:
    planned = read(
        {"id": "7", "entity_metadata": metadata}, models.GuildScheduledEvent
    )

    place = planned.entity_metadata and planned.entity_metadata.location
    assert place == (metadata or {}).get("location")


@pytest.mark.parametrize(
    ("nick", "name"), [(None, "Ada"), ("Countess", "Countess")]
)
def test_who_wants_to_come_is_known_as_a_member_too(
    nick: str | None, name: str
) -> None:
    ada = {"id": "5", "username": "ada", "global_name": "Ada"}

    guest = read(
        {"user_id": "5", "user": ada, "member": {"nick": nick}},
        models.GuildScheduledEventUser,
    )

    assert guest.member is not None
    assert guest.member.user is guest.user
    assert guest.member.display_name == name
    assert guest.member.mention == "<@5>"


def test_who_wants_to_come_can_be_only_an_id() -> None:
    member = {"nick": "Countess", "user": {"id": "5"}}

    unknown = read({"user_id": "5"}, models.GuildScheduledEventUser)
    known = read({"member": member}, models.GuildScheduledEventUser)

    assert unknown.member is None
    assert known.member is not None
    assert known.member.mention == "<@5>"


# Services and people from outside.


def test_an_integration_can_be_a_bot_or_a_channel_on_twitch() -> None:
    bot = read(
        {
            "id": "1",
            "type": "discord",
            "name": "Phobos",
            "account": {"id": "8", "name": "Phobos"},
            "application": {"id": "8", "name": "Phobos"},
            "scopes": ["bot", "applications.commands"],
        },
        models.Integration,
    )
    channel = read(
        {
            "id": "2",
            "type": "twitch",
            "name": None,
            "account": {"id": "ada_live", "name": "Ada"},
            "expire_behavior": 0,
            "expire_grace_period": 7,
        },
        models.Integration,
    )

    assert bot.application is not None
    assert bot.expire_behavior is None
    assert "bot" in bot.scopes
    assert channel.account is not None
    assert channel.account.id == "ada_live"
    assert channel.expire_behavior == (
        models.IntegrationExpireBehavior.REMOVE_ROLE
    )


def test_an_integration_from_the_audit_log_claims_nothing() -> None:
    raw = {"id": "1", "type": "twitch", "name": "Ada", "account": {"id": "a"}}

    service = read(raw, models.Integration)

    for name in ("enabled", "syncing", "enable_emoticons", "revoked"):
        assert getattr(service, name) is None, name


@pytest.mark.parametrize(
    ("field_type", "response"),
    [
        ("TERMS", True),
        ("MULTIPLE_CHOICE", 0),
        ("TEXT_INPUT", "5"),  # It looks like a number, but it is text.
        ("PARAGRAPH", "true"),
        ("PARAGRAPH", None),
    ],
)
def test_an_answer_in_a_form_keeps_its_type(
    field_type: str, response: bool | int | str | None
) -> None:
    request = read(
        {
            "id": "1",
            "application_status": "SUBMITTED",
            "form_responses": [
                {"field_type": field_type, "response": response}
            ],
        },
        models.GuildJoinRequest,
    )

    assert request.form_responses is not None
    answer = request.form_responses[0].response
    assert answer == response
    assert type(answer) is type(response)
