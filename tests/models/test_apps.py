"""Apps, teams, purchases, lobbies, OAuth2, and what a bot asks first."""

import datetime
import traceback
from typing import Any

import msgspec
import pytest

from phobos import errors
from phobos import models


def read[T](value: object, kind: type[T]) -> T:
    return models.decode(msgspec.json.encode(value), kind)


def days_from_now(days: int) -> str:
    now = datetime.datetime.now(datetime.UTC)
    return (now + datetime.timedelta(days=days)).isoformat()


def test_an_app_in_an_invite_claims_nothing_that_discord_left_out() -> None:
    app = read({"id": "1", "name": "Quiz", "icon": None}, models.Application)

    # False or 0 would be an answer. Nobody asked Discord yet.
    assert app.bot_public is None
    assert app.approximate_guild_count is None
    assert app.event_webhooks_status is None
    assert app.owner_id is None
    assert app.icon_url is None
    assert app.cover_image_url is None


def test_an_app_knows_where_its_pictures_are() -> None:
    app = read(
        {"id": "7", "icon": "ab12", "cover_image": "cd34"}, models.Application
    )

    assert app.icon_url == "https://cdn.discordapp.com/app-icons/7/ab12.png"
    assert (
        app.cover_image_url
        == "https://cdn.discordapp.com/app-icons/7/cd34.png"
    )


def test_people_add_an_app_on_its_own_page_or_on_that_of_discord() -> None:
    page = "https://quiz.example/add"

    assert read({"id": "7"}, models.Application).install_url == (
        "https://discord.com/oauth2/authorize?client_id=7"
    )
    assert (
        read(
            {"id": "7", "custom_install_url": page}, models.Application
        ).install_url
        == page
    )


@pytest.mark.parametrize(
    ("app", "owner"),
    [
        ({"owner": {"id": "3"}, "team": None}, 3),
        # The owner of the team counts, whoever stands in `owner`.
        (
            {"owner": {"id": "3"}, "team": {"id": "5", "owner_user_id": "4"}},
            4,
        ),
        ({"owner": {"id": "3"}, "team": {"id": "5"}}, None),
    ],
)
def test_the_owner_of_a_team_owns_its_apps(
    app: dict[str, object], owner: int | None
) -> None:
    assert read({"id": "1", **app}, models.Application).owner_id == owner


def test_flags_are_complete_whichever_field_discord_sends() -> None:
    gateway = models.ApplicationFlags.GATEWAY_PRESENCE
    old = read({"id": "1", "flags": 1 << 12}, models.Application)
    new = read(
        {"id": "1", "flags": 1 << 12, "flags_new": str(1 << 40 | 1 << 12)},
        models.Application,
    )

    assert old.all_flags == gateway
    assert new.flags == gateway
    assert new.all_flags == gateway | models.ApplicationFlags(1 << 40)


@pytest.mark.parametrize(
    ("bits", "expected"),
    [
        (0, (False, False, False)),
        (1 << 12, (True, False, False)),
        (1 << 13, (True, False, False)),
        (1 << 14, (False, True, False)),
        (1 << 15, (False, True, False)),
        (1 << 18, (False, False, True)),
        (1 << 19, (False, False, True)),
        (1 << 23, (False, False, False)),
    ],
)
def test_an_app_knows_its_intents_however_large_the_bot_is(
    bits: int, expected: tuple[bool, bool, bool]
) -> None:
    # The gateway sends one of the two fields, and REST sends both.
    for fields in ({"flags": bits}, {"flags_new": str(bits)}):
        app = read({"id": "1", **fields}, models.Application)

        assert expected == (
            app.has_presences_intent,
            app.has_members_intent,
            app.has_message_content_intent,
        )


def test_an_app_asks_for_other_things_in_each_place() -> None:
    raw = {
        "id": "1",
        "integration_types_config": {
            "0": {
                "oauth2_install_params": {
                    "scopes": ["bot", "newer.than.phobos"],
                    "permissions": "2048",
                }
            },
            "1": {},
            "7": {},  # A third place, which Discord may add one day.
        },
    }

    app = read(raw, models.Application)
    places = app.integration_types_configuration
    server = places[models.ApplicationIntegrationType.GUILD_INSTALL]
    person = places[models.ApplicationIntegrationType.USER_INSTALL]

    assert len(places) == 3
    assert server.oauth2_install_parameters is not None
    assert server.oauth2_install_parameters.permissions == 2048
    assert server.oauth2_install_parameters.scopes == (
        models.OAuth2Scope.BOT,
        "newer.than.phobos",
    )
    assert person.oauth2_install_parameters is None

    # Python has whole words, and Discord still gets its own names.
    again = msgspec.json.decode(models.encode(app))
    assert "install_params" in again
    assert "oauth2_install_params" in again["integration_types_config"]["0"]


def test_a_team_knows_its_picture_and_who_said_yes() -> None:
    team = read(
        {
            "id": "5",
            "icon": "ab12",
            "members": [
                {"membership_state": 1, "role": "admin"},
                {"membership_state": 2, "role": "read_only"},
            ],
        },
        models.Team,
    )

    assert team.icon_url == "https://cdn.discordapp.com/team-icons/5/ab12.png"
    assert [
        member.role
        for member in team.members
        if member.membership_state is models.TeamMembershipState.ACCEPTED
    ] == [models.TeamMemberRole.READ_ONLY]
    assert read({"id": "5", "icon": None}, models.Team).icon_url is None


@pytest.mark.parametrize(
    ("fields", "is_active"),
    [
        ({}, True),
        ({"starts_at": None, "ends_at": None}, True),
        ({"starts_at": days_from_now(-9), "ends_at": days_from_now(9)}, True),
        ({"starts_at": days_from_now(9)}, False),
        ({"ends_at": days_from_now(-9)}, False),
        ({"deleted": True}, False),
        ({"consumed": True}, False),
    ],
)
def test_an_entitlement_knows_whether_it_gives_something(
    fields: dict[str, object], is_active: bool
) -> None:
    entitlement = read({"id": "1", **fields}, models.Entitlement)

    assert entitlement.is_active is is_active


def test_nobody_knows_yet_whether_someone_pays() -> None:
    # Zero is ACTIVE, so it must not be what a missing status becomes.
    assert read({"id": "1"}, models.Subscription).status is None
    assert (
        read({"id": "1", "status": 0}, models.Subscription).status
        is models.SubscriptionStatus.ACTIVE
    )


def test_a_field_of_a_game_keeps_the_kind_of_its_value() -> None:
    profile = read(
        {
            "metadata": {"seen": [1, None]},
            "data": {
                "primary": {"total_wins": 0},
                "dynamic": [
                    {"type": 1, "name": "seed", "value": "0012"},
                    {"type": 2, "name": "level", "value": 12},
                    {"type": 2, "name": "speed", "value": 1.5},
                    {"type": 3, "name": "map", "value": {"url": "https://m"}},
                ],
            },
        },
        models.ApplicationIdentityProfile,
    )

    assert profile.data is not None
    assert [field.value for field in profile.data.dynamic] == [
        "0012",
        12,
        1.5,
        models.GameProfileMedia(url="https://m"),
    ]
    assert isinstance(profile.data.dynamic[1].value, int)  # 12, not 12.0.
    assert profile.metadata == {"seen": [1, None]}
    assert profile.data.primary is not None
    assert profile.data.primary.total_wins == 0
    assert profile.data.primary.total_kills is None


def test_a_token_never_shows_itself() -> None:
    raw = {
        "access_token": "first",
        "refresh_token": "second",
        "id_token": "third",
        "token_type": "Bearer",
        "expires_in": 604800,
    }

    token = read(raw, models.AccessToken)

    for word in ("first", "second", "third"):
        assert word not in f"{token} {token!r}"
    assert token.access_token.reveal() == "first"
    assert token.type == "Bearer"
    # Whoever keeps a token in a database gets all of it back.
    assert read_again(token) == token


def read_again(token: models.AccessToken) -> models.AccessToken:
    return models.decode(models.encode(token), models.AccessToken)


PLAIN: list[dict[str, Any]] = [
    {"access_token": "top-secret"},
    {"access_token": None},
    {"refresh_token": "top-secret"},
    {"id_token": "top-secret"},
    {"expires_at": "2026-12-28T12:00:00+00:00"},
]


@pytest.mark.parametrize("given", PLAIN, ids=lambda given: next(iter(given)))
def test_a_token_from_a_table_says_what_is_missing(
    given: dict[str, Any],
) -> None:
    # As plain text, every log would show it.
    secret = models.Secret("a")

    with pytest.raises(ValueError, match=f"`{next(iter(given))}`") as caught:
        models.AccessToken(**{"access_token": secret} | given)

    told = traceback.TracebackException.from_exception(
        caught.value, capture_locals=True
    )
    shown = [f"{frame.locals}" for frame in told.stack[1:]]
    assert shown
    assert "top-secret" not in f"{caught.value} {shown}"


def test_the_token_of_a_player_says_when_it_ends() -> None:
    token = read(
        {"access_token": "first", "expires_at_s": 1_798_280_430},
        models.AccessToken,
    )

    assert token.expires_at == datetime.datetime(
        2026, 12, 26, 10, 20, 30, tzinfo=datetime.UTC
    )
    assert read_again(token) == token


def test_one_scope_is_never_taken_for_another() -> None:
    token = read(
        {"access_token": "a", "scope": "identify.premium guilds.join"},
        models.AccessToken,
    )

    assert "identify" in token.scope  # The mistake that `scopes` prevents.
    assert models.OAuth2Scope.IDENTIFY not in token.scopes
    assert token.scopes == (
        models.OAuth2Scope.IDENTIFY_PREMIUM,
        models.OAuth2Scope.GUILDS_JOIN,
    )
    # A person who only adds the bot allows nothing else.
    only_bot = read({"access_token": "a", "scope": ""}, models.AccessToken)
    assert only_bot.scopes == ()


def test_a_public_key_has_names_that_people_can_read() -> None:
    keys = read(
        {
            "keys": [
                {
                    "kty": "RSA",
                    "use": "sig",
                    "kid": "one",
                    "n": "AQAB",
                    "e": "AQAC",
                    "alg": "RS256",
                }
            ]
        },
        models.OAuth2Keys,
    )

    assert keys.keys == (
        models.OAuth2Key(
            key_id="one",
            key_type="RSA",
            algorithm="RS256",
            use="sig",
            modulus="AQAB",
            exponent="AQAC",
        ),
    )


def test_a_bot_without_a_token_learns_only_the_address() -> None:
    found = read({"url": "wss://gateway"}, models.GatewayInformation)

    assert found.shards is None
    assert found.session_start_limit is None
    with pytest.raises(errors.DecodeError, match="url"):
        read({"shards": 1}, models.GatewayInformation)


def test_a_missing_limit_does_not_look_like_a_used_one() -> None:
    limit = read({}, models.SessionStartLimit)

    assert limit.remaining is None
    assert limit.max_concurrency == 1


def test_a_lobby_and_its_messages_load() -> None:
    lobby = read(
        {
            "id": "1",
            "metadata": None,
            "members": [{"id": "3", "metadata": {"level": "9"}, "flags": 3}],
            "linked_channel": {"id": "8", "type": 0},
        },
        models.Lobby,
    )
    message = read(
        {
            "id": "2",
            "lobby_id": "1",
            "channel_id": "1",
            "content": "hi",
            "author": {"id": "3"},
            "lobby_member": {"additional_name": "Twindly"},
        },
        models.LobbyMessage,
    )

    assert lobby.metadata is None
    member = lobby.members[0]
    assert member.metadata == {"level": "9"}
    # The second flag is newer than Phobos.
    assert member.flags & models.LobbyMemberFlags.CAN_LINK_LOBBY
    assert message.lobby_member is not None
    assert message.lobby_member.additional_name == "Twindly"


@pytest.mark.parametrize(
    "fields",
    [
        # Between two players without an account on Discord.
        {"flags": 0, "application_id": "9", "channel": {"id": "3", "type": 1}},
        # As the example of GAME_DIRECT_MESSAGE_UPDATE.
        {"channel_id": "3", "recipient_id": "3"},
        # Someone answers from the Discord app, so it is a whole message.
        {
            "channel_id": "8",
            "channel": {"id": "8", "type": 1},
            "type": 19,
            "tts": False,
            "embeds": [],
            "mentions": [],
            "attachments": [{"id": "5", "filename": "a.png"}],
            "timestamp": "2025-08-14T18:09:37.947000+00:00",
        },
    ],
)
def test_a_direct_message_from_a_game_comes_in_three_forms(
    fields: dict[str, object],
) -> None:
    raw = {"id": "1", "content": "hi", "author": {"id": "4"}, **fields}

    message = read(raw, models.GameDirectMessage)

    assert message.content == "hi"
    assert message.author is not None
    assert message.author.id == 4


def test_a_lobby_invite_is_a_link() -> None:
    assert (
        read({"code": "abc"}, models.LobbyInvite).url
        == "https://discord.gg/abc"
    )
