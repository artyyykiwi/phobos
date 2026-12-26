"""People, roles, presences and voice, as Discord sends them."""

import datetime

import msgspec
import pytest

from phobos import errors
from phobos import models

CDN = "https://cdn.discordapp.com"
GUILD = models.Snowflake(7)


def read[T](value: object, kind: type[T]) -> T:
    return models.decode(msgspec.json.encode(value), kind)


def member(**fields: object) -> models.Member:
    return read(fields, models.Member)


@pytest.mark.parametrize(
    ("discriminator", "number"),
    [
        ("0", 5),  # A new name. The ID decides.
        ("0000", 5),  # A webhook.
        ("", 5),  # Discord wants to remove the field one day.
        ("1337", 2),  # A bot. Its four digits decide.
        ("0005", 0),
        ("odd", 5),
    ],
)
def test_everybody_without_a_picture_gets_one(
    discriminator: str, number: int
) -> None:
    user = read(
        {"id": str(11 << 22 | 4095), "discriminator": discriminator},
        models.User,
    )

    assert user.default_avatar_url == f"{CDN}/embed/avatars/{number}.png"
    assert user.avatar_url == user.default_avatar_url
    assert user.banner_url is None


def test_a_bot_recognizes_itself() -> None:
    me = read({"id": "5", "mfa_enabled": True}, models.User)
    author = read({"id": "5", "username": "phobos"}, models.User)
    mentioned = read({"id": "5", "member": {}}, models.MentionedUser)
    ada = read({"id": "6", "username": "ada"}, models.User)

    assert me == author
    assert me == mentioned
    assert mentioned == me
    assert me in (ada, mentioned)
    assert me != ada
    assert me != me.id


def test_a_picture_of_their_own_wins() -> None:
    user = read({"id": "5", "avatar": "abc", "banner": "a_def"}, models.User)

    assert user.avatar_url == f"{CDN}/avatars/5/abc.png"
    assert user.banner_url == f"{CDN}/banners/5/a_def.webp?animated=true"
    assert models.with_size(user.avatar_url, 64).endswith("abc.png?size=64")


def test_a_decoration_is_never_asked_for_as_webp() -> None:
    decoration = models.AvatarDecorationData(asset="a_fed43")

    assert decoration.url == f"{CDN}/avatar-decoration-presets/a_fed43.png"


@pytest.mark.parametrize(
    ("data", "url"),
    [
        (
            {"identity_guild_id": "9", "badge": "abc"},
            f"{CDN}/guild-tag-badges/9/abc.png",
        ),
        ({"identity_guild_id": "9", "badge": None}, None),
        ({"identity_guild_id": None, "badge": "abc"}, None),
    ],
)
def test_a_server_tag_has_a_picture(data: object, url: str | None) -> None:
    assert read(data, models.UserPrimaryGuild).badge_url == url


def test_it_is_clear_who_took_a_server_tag_off() -> None:
    by_person = read({"identity_enabled": False}, models.UserPrimaryGuild)
    by_discord = read({"identity_enabled": None}, models.UserPrimaryGuild)

    assert by_person.identity_enabled is False
    assert by_discord.identity_enabled is None


def test_nothing_is_claimed_about_a_stranger() -> None:
    user = read({"id": "5"}, models.User)

    assert user.mfa_enabled is None
    assert user.verified is None
    assert user.premium_type is None
    assert user.locale is None


@pytest.mark.parametrize(
    ("fields", "name"),
    [
        ({"nick": "Boss", "user": {"id": "5", "username": "ada"}}, "Boss"),
        ({"user": {"id": "5", "username": "ada", "global_name": "A"}}, "A"),
        ({"nick": None, "user": {"id": "5", "username": "ada"}}, "ada"),
        ({"nick": "Boss"}, "Boss"),  # The member of a message.
        ({}, ""),
    ],
)
def test_a_member_has_the_name_that_the_server_shows(
    fields: dict[str, object], name: str
) -> None:
    assert member(**fields).display_name == name


def test_a_member_can_be_mentioned() -> None:
    assert member(user={"id": "5"}).mention == "<@5>"
    assert not member().mention


def test_a_member_has_the_pictures_that_the_server_shows() -> None:
    user = {"id": "5", "avatar": "abc", "banner": "def"}
    usual = member(user=user)
    special = member(user=user, avatar="a_ghi", banner="jkl")

    assert usual.find_avatar_url(GUILD) == f"{CDN}/avatars/5/abc.png"
    assert usual.find_banner_url(GUILD) == f"{CDN}/banners/5/def.png"
    assert special.find_avatar_url(GUILD) == (
        f"{CDN}/guilds/7/users/5/avatars/a_ghi.webp?animated=true"
    )
    assert special.find_banner_url(GUILD) == (
        f"{CDN}/guilds/7/users/5/banners/jkl.png"
    )


def test_a_member_from_discord_needs_no_id_for_its_pictures() -> None:
    raw = models.encode(member(user={"id": "5"}, avatar="a_ghi", banner="jkl"))
    special = models.decode(raw, models.Member, guild_id=GUILD)

    assert special.find_avatar_url() == special.find_avatar_url(GUILD)
    assert special.find_banner_url() == special.find_banner_url(GUILD)


def test_a_picture_of_an_unknown_server_is_no_guess() -> None:
    user = {"id": "5", "avatar": "abc", "banner": "def"}
    usual = member(user=user)
    special = member(user=user, avatar="a_ghi", banner="jkl")

    assert usual.find_avatar_url() == f"{CDN}/avatars/5/abc.png"
    assert usual.find_banner_url() == f"{CDN}/banners/5/def.png"
    with pytest.raises(errors.NotConnectedError, match="find_avatar_url"):
        special.find_avatar_url()
    with pytest.raises(errors.NotConnectedError, match="find_banner_url"):
        special.find_banner_url()


def test_a_member_without_any_picture() -> None:
    plain = member(user={"id": "5"})
    nobody = member(avatar="abc", banner="def")

    assert plain.find_avatar_url(GUILD) == f"{CDN}/embed/avatars/0.png"
    assert plain.find_banner_url(GUILD) is None
    assert nobody.find_avatar_url(GUILD) is None
    assert nobody.find_banner_url(GUILD) is None


@pytest.mark.parametrize(
    ("minutes", "is_timed_out"), [(None, False), (-1, False), (1, True)]
)
def test_an_old_timeout_is_no_timeout(
    minutes: int | None, *, is_timed_out: bool
) -> None:
    end = None
    if minutes is not None:
        now = datetime.datetime.now(datetime.UTC)
        end = (now + datetime.timedelta(minutes=minutes)).isoformat()

    someone = member(communication_disabled_until=end)

    assert someone.is_timed_out is is_timed_out


def test_silence_does_not_mean_that_someone_can_speak() -> None:
    assert member().mute is None
    assert member().deaf is None
    assert member(mute=False).mute is False


def test_null_means_yes_in_the_tags_of_a_role() -> None:
    raw = {"id": "1", "tags": {"premium_subscriber": None}}
    boosters = read(raw, models.Role)
    normal = read({"id": "1"}, models.Role)

    assert boosters.tags.premium_subscriber
    assert not boosters.tags.available_for_purchase
    assert not boosters.tags.guild_connections
    assert not normal.tags.premium_subscriber
    assert read(
        {"available_for_purchase": None}, models.RoleTags
    ).available_for_purchase
    assert read({"guild_connections": None}, models.RoleTags).guild_connections


def test_tags_stay_what_they_are_on_the_way_back() -> None:
    raw = msgspec.json.encode({"bot_id": "5", "premium_subscriber": None})

    tags = models.decode(raw, models.RoleTags)
    written = models.encode(tags)

    assert models.decode(written, models.RoleTags) == tags
    assert b"available_for_purchase" not in written


def test_a_role_has_a_picture_and_colors() -> None:
    role = read(
        {"id": "5", "icon": "abc", "colors": {"primary_color": 255}},
        models.Role,
    )

    assert role.icon_url == f"{CDN}/role-icons/5/abc.png"
    assert role.colors == models.RoleColors(primary_color=255)
    assert read({"id": 0, "colors": None}, models.Role).icon_url is None


def test_a_presence_can_know_nothing_but_an_id() -> None:
    presence = read({"user": {"id": "5"}}, models.Presence)

    assert presence.user.id == 5
    assert presence.status is None
    assert presence.activities == ()
    assert presence.client_status.mobile is None


def test_a_presence_says_where_someone_is_online() -> None:
    presence = read(
        {
            "user": {"id": "5"},
            "status": "dnd",
            "client_status": {"mobile": "dnd", "vr": "from_tomorrow"},
        },
        models.Presence,
    )

    assert presence.status == models.Status.DND
    assert presence.client_status.mobile == models.Status.DND
    assert presence.client_status.desktop is None
    assert presence.client_status.vr == "from_tomorrow"


@pytest.mark.parametrize(
    ("name", "url"),
    [
        ("351371005538729000", f"{CDN}/app-assets/3/351371005538729000.png"),
        (
            "mp:external/x/https/example.com/a.png",
            "https://media.discordapp.net/external/x/https/example.com/a.png",
        ),
        ("spotify:ab67616d", None),  # Not in Discord's documentation.
        ("../../../secrets", None),
        ("", None),
        (None, None),
    ],
)
def test_an_activity_knows_where_its_pictures_are(
    name: str | None, url: str | None
) -> None:
    large = read(
        {"application_id": "3", "assets": {"large_image": name}},
        models.Activity,
    )
    small = read(
        {"application_id": "3", "assets": {"small_image": name}},
        models.Activity,
    )

    assert (large.large_image_url, large.small_image_url) == (url, None)
    assert (small.large_image_url, small.small_image_url) == (None, url)


def test_an_activity_without_an_app_or_pictures() -> None:
    raw = {"assets": {"large_image": "351371005538729000"}}

    assert read(raw, models.Activity).large_image_url is None
    assert models.Activity().large_image_url is None


def test_an_activity_has_a_beginning_and_an_end() -> None:
    times = read(
        {"start": 1_798_279_200_500, "end": 1_798_282_800_000},
        models.ActivityTimestamps,
    )

    assert times.started_at == datetime.datetime(
        2026, 12, 26, 10, 0, 0, 500_000, tzinfo=datetime.UTC
    )
    assert times.ends_at == datetime.datetime(
        2026, 12, 26, 11, tzinfo=datetime.UTC
    )


@pytest.mark.parametrize("number", [None, 10**17, 10**20, -(10**17)])
def test_a_number_that_cannot_be_a_date_is_none(number: int | None) -> None:
    times = models.ActivityTimestamps(start=number, end=number)

    assert times.started_at is None
    assert times.ends_at is None


def test_the_secrets_of_a_game_stay_secret() -> None:
    names = ("join", "spectate", "match")
    activity = read(
        {"secrets": {name: "open sesame" for name in names}}, models.Activity
    )

    assert "open sesame" not in repr(activity)
    for name in names:
        secret = getattr(activity.secrets, name)
        assert secret == models.Secret("open sesame")


def test_the_buttons_of_an_activity_are_only_texts() -> None:
    activity = read({"buttons": ["Watch", "Join"]}, models.Activity)

    assert activity.buttons == ("Watch", "Join")


@pytest.mark.parametrize(
    ("state", "is_deafened", "is_muted"),
    [
        ({}, False, False),
        ({"deaf": True}, True, False),
        ({"self_deaf": True}, True, False),
        ({"mute": True}, False, True),
        ({"self_mute": True}, False, True),
        ({"suppress": True}, False, True),
    ],
)
def test_there_are_many_ways_to_be_silent(
    state: dict[str, object], *, is_deafened: bool, is_muted: bool
) -> None:
    voice = read({"user_id": "5", **state}, models.VoiceState)

    assert voice.is_deafened is is_deafened
    assert voice.is_muted is is_muted


def test_someone_leaves_voice() -> None:
    state = read({"user_id": "5", "channel_id": None}, models.VoiceState)

    assert state.channel_id is None


def test_the_id_of_a_voice_region_is_a_word() -> None:
    assert read({"id": "us-west"}, models.VoiceRegion).id == "us-west"


def test_a_linked_account_can_be_from_a_new_service() -> None:
    connection = read(
        {"id": "not a number", "type": "from_tomorrow", "visibility": 1},
        models.Connection,
    )

    assert connection.id == "not a number"
    assert connection.type == "from_tomorrow"
    assert connection.visibility == models.ConnectionVisibility.EVERYONE


def test_a_role_connection_can_be_sent() -> None:
    record = models.ApplicationRoleConnectionMetadata(
        type=models.ApplicationRoleConnectionMetadataType.INTEGER_EQUAL,
        key="level",
        name="Level",
        name_localizations={models.Locale.GERMAN: "Stufe"},
        description="How far someone is",
    )

    assert msgspec.json.decode(models.encode(record)) == {
        "type": 3,
        "key": "level",
        "name": "Level",
        "name_localizations": {"de": "Stufe"},
        "description": "How far someone is",
        "description_localizations": None,
    }


def test_openid_calls_an_id_a_subject() -> None:
    person = read({"sub": "5", "locale": "de"}, models.OpenIDUserInformation)

    assert person.id == 5
    assert person.locale == models.Locale.GERMAN
    assert person.email_verified is None


def test_a_pack_of_stickers_may_have_no_description() -> None:
    raw = {"id": "1", "description": None}

    assert read(raw, models.StickerPack).description is None
