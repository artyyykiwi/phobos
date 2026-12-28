"""An ID, a time or a list of another kind says what to write instead."""

from collections.abc import AsyncIterator
import datetime
from typing import Any

import pytest

from fake_discord import rest as fake_rest
from fake_discord import shapes
from models import recorder
from phobos import errors
from phobos import models
from phobos import permissions
from phobos import restful

DAY = datetime.timedelta(days=1)
SERVER = 20

CHANNEL = models.Channel(id=models.Snowflake(5))
USER = models.User(id=models.Snowflake(7), username="ada")
MEMBER = models.Member(user=USER)

NO_NUMBER = "An ID must be a number, but this is "
WRONG_IDS: dict[str, tuple[Any, str]] = {
    "text": ("5", "a text. Write int(...)."),
    "path": ("5/messages", "a text. Write int(...)."),
    "channel": (CHANNEL, "Channel. Write channel.id."),
    "member": (MEMBER, "Member. Write member.id."),
    "none": (None, "NoneType."),
    "list": ([5], "list."),
}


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
def guild(rest) -> models.Guild:
    """Returns a server that acts through the client."""
    empty = models.Guild(id=models.Snowflake(SERVER))
    return models.connect(empty, rest, guild_id=SERVER)


@pytest.fixture
def member(rest) -> models.Member:
    return models.connect(MEMBER, rest, guild_id=SERVER)


@pytest.mark.parametrize("kind", WRONG_IDS)
async def test_the_client_says_what_an_id_is(discord, rest, kind) -> None:
    wrong, text = WRONG_IDS[kind]

    for call in (
        lambda: rest.send_message(wrong, "Hi"),
        lambda: rest.get_channel(wrong),
        lambda: rest.create_guild_ban(1, wrong),
        lambda: rest.bulk_guild_ban(1, user_ids=[wrong]),
        lambda: rest.set_commands(wrong, []),
    ):
        with pytest.raises(ValueError) as caught:
            await call()
        assert str(caught.value) == NO_NUMBER + text

    assert discord.calls == []


@pytest.mark.parametrize("wrong", ["8", "@everyone", None], ids=repr)
async def test_a_method_of_a_model_says_what_an_id_is(
    discord, guild, member, wrong
) -> None:
    for call in (
        lambda: guild.fetch_member(wrong),
        lambda: guild.kick(wrong),
        lambda: guild.ban(wrong),
        lambda: guild.bulk_ban([wrong]),
        lambda: member.add_role(wrong),
        lambda: member.remove_role(wrong),
        lambda: member.edit(roles=[wrong]),
    ):
        with pytest.raises(ValueError) as caught:
            await call()
        kind = "NoneType." if wrong is None else "a text. Write int(...)."
        assert str(caught.value) == NO_NUMBER + kind

    assert discord.calls == []


async def test_a_client_of_your_own_gets_no_wrong_id_either() -> None:
    client = recorder.Recorder()
    member = models.connect(MEMBER, client, guild_id=SERVER)
    guild = models.connect(
        models.Guild(id=models.Snowflake(SERVER)), client, guild_id=SERVER
    )

    for call in (
        member.add_role("8"),
        guild.fetch_member("8"),
        guild.create_channel(name="x", parent_id="8"),
        guild.create_emoji(name="x", image=b"", roles=["8"]),
    ):
        with pytest.raises(ValueError, match="this is a text"):
            await call

    assert client.calls == []


async def test_objects_with_an_id_work_in_the_methods(
    discord, guild, member
) -> None:
    discord.reply_next(None, None, None)

    await guild.ban(USER)
    await guild.ban(member)
    await member.add_role(models.Role(id=models.Snowflake(8)))

    assert [call.path for call in discord.calls] == [
        "/guilds/20/bans/7",
        "/guilds/20/bans/7",
        "/guilds/20/members/7/roles/8",
    ]


async def test_exceptions_are_a_list_and_no_dict(discord, rest, guild) -> None:
    secret = models.PermissionOverwrite.for_role(
        guild, deny=permissions.Permissions.VIEW_CHANNEL
    )
    channel = models.connect(CHANNEL, rest, guild_id=SERVER)

    for wrong in ({guild: secret}, secret):
        for call in (
            guild.create_channel(name="x", permission_overwrites=wrong),
            channel.edit(permission_overwrites=wrong),
            rest.create_guild_channel(
                1, name="x", permission_overwrites=wrong
            ),
            rest.modify_channel(5, permission_overwrites=wrong),
        ):
            with pytest.raises(ValueError) as caught:
                await call
            assert str(caught.value) == (
                "permission_overwrites is a list. Write "
                "[models.PermissionOverwrite.for_role(guild, deny=...)]."
            )

    assert discord.calls == []


async def test_permissions_travel_as_text(discord, rest, guild) -> None:
    """A program that reads JSON may round a number this large."""
    newest = permissions.Permissions(1 << 60)
    everyone = models.PermissionOverwrite.for_role(guild, deny=newest)
    command = models.ApplicationCommand(
        type=models.CommandType.USER,
        name="a",
        default_member_permissions=newest,
    )
    install = models.InstallParameters(permissions=newest)
    in_servers = models.ApplicationIntegrationTypeConfiguration(
        oauth2_install_parameters=install
    )
    text = str(1 << 60)
    role = {"id": "5", "name": "a"}
    channel = {"id": "5", "type": 0}
    app = role | {"description": "", "verify_key": ""}
    discord.reply_next(role, role, None, channel, channel, None, app)

    await guild.create_role(name="a", permissions=newest)
    await rest.modify_guild_role(1, 2, permissions=newest)
    await rest.edit_channel_permissions(
        5, 6, type=models.PermissionOverwriteType.ROLE, allow=newest
    )
    await guild.create_channel(name="a", permission_overwrites=[everyone])
    await rest.modify_channel(5, permission_overwrites=(everyone,))
    await rest.set_commands(1, [command, {"name": "c", "permissions": newest}])
    await rest.edit_current_application(
        install_parameters=install,
        integration_types_configuration={
            models.ApplicationIntegrationType.GUILD_INSTALL: in_servers
        },
    )

    made, changed, exception, *channels, commands, settings = (
        call.json for call in discord.calls
    )
    assert made["permissions"] == changed["permissions"] == text
    assert exception["allow"] == text
    for one in channels:
        assert one["permission_overwrites"] == [
            {"id": "20", "type": 0, "allow": "0", "deny": text}
        ]
    # What a command leaves out stays out.
    assert commands == [
        {"type": 2, "name": "a", "default_member_permissions": text},
        {"name": "c", "permissions": text},
    ]
    assert settings["install_params"]["permissions"] == text
    (servers,) = settings["integration_types_config"].values()
    assert servers["oauth2_install_params"]["permissions"] == text


@pytest.mark.parametrize("span", [DAY, 86_400], ids=["timedelta", "number"])
async def test_a_ban_takes_a_time_or_seconds(
    discord, rest, guild, member, span
) -> None:
    discord.reply_next(None, None, None, *[{}] * 2)

    await member.ban(delete_message_seconds=span)
    await guild.ban(USER, delete_message_seconds=span)
    await rest.create_guild_ban(20, 7, delete_message_seconds=span)
    await guild.bulk_ban([USER], delete_message_seconds=span)
    await rest.bulk_guild_ban(20, user_ids=[7], delete_message_seconds=span)

    assert len(discord.calls) == 5
    for call in discord.calls:
        sent = call.json["delete_message_seconds"]
        assert (sent, type(sent)) == (86_400, int)


@pytest.mark.parametrize("wrong", ["1d", 1.5, [60]], ids=repr)
async def test_a_ban_refuses_what_is_no_time(
    discord, guild, member, wrong
) -> None:
    for call in (
        member.ban(delete_message_seconds=wrong),
        guild.ban(USER, delete_message_seconds=wrong),
        guild.bulk_ban([USER], delete_message_seconds=wrong),
    ):
        with pytest.raises(ValueError) as caught:
            await call
        assert str(caught.value) == (
            "delete_message_seconds needs a datetime.timedelta or a number "
            f"of seconds, but this is {type(wrong).__name__}."
        )

    assert discord.calls == []


@pytest.mark.parametrize("wrong", [600, 0, 1.5, "10m"], ids=repr)
async def test_a_timeout_refuses_what_is_no_time(
    discord, member, wrong
) -> None:
    with pytest.raises(ValueError) as caught:
        await member.timeout(wrong)

    assert str(caught.value) == (
        "timeout needs a time, such as datetime.timedelta(minutes=10), but "
        f"this is {type(wrong).__name__}."
    )
    assert discord.calls == []


@pytest.mark.parametrize("wrong", [600, "10m", DAY], ids=repr)
async def test_the_end_of_a_timeout_is_a_moment(
    discord, rest, member, wrong
) -> None:
    for call in (
        member.edit(communication_disabled_until=wrong),
        rest.modify_guild_member(20, 7, communication_disabled_until=wrong),
    ):
        with pytest.raises(ValueError) as caught:
            await call
        assert str(caught.value) == (
            "communication_disabled_until needs a datetime.datetime with a "
            f"time zone, but this is {type(wrong).__name__}. "
            "member.timeout(...) takes a datetime.timedelta too."
        )

    assert discord.calls == []


async def test_a_timeout_goes_out_as_a_moment(discord, member) -> None:
    discord.reply_next(*[{"roles": []}] * 3)
    end = datetime.datetime(2030, 1, 2, tzinfo=datetime.UTC)

    before = datetime.datetime.now(datetime.UTC)
    await member.timeout(DAY)
    await member.timeout(end)
    await member.timeout(None)

    span, moment, nothing = (
        call.json["communication_disabled_until"] for call in discord.calls
    )
    assert datetime.datetime.fromisoformat(span) - before >= DAY
    assert datetime.datetime.fromisoformat(moment) == end
    assert nothing is None


@pytest.mark.parametrize(
    ("data", "place"),
    [
        ([{"options": [], "allow": 8}], "0.allow"),
        ({"permission_overwrites": [{"id": 5, "type": 0}]}, "id"),
        ({"message_reference": {"message_id": 5}}, "message_id"),
        ({"sticker_ids": ["5", 6]}, "sticker_ids"),
        ({"sticker_ids": ["5", None]}, "sticker_ids"),
        ({"components": [{"type": 1, "id": "5"}]}, "components.0.id"),
        ({"accessory": {"id": "5"}}, "accessory.id"),
        ({"attachments": [{"id": True}]}, "attachments.0.id"),
        ({"flags": "64"}, "flags"),
        ({"flags": True}, "flags"),
        ({"tts": 1}, "tts"),
        ({"tts": "true"}, "tts"),
        ({"content": 5}, "content"),
        ({"embeds": {"title": "x"}}, "embeds"),
        ({"embeds": [{"timestamp": "2030-01-02T03:04:05"}]}, "timestamp"),
        ({"embeds": [{"timestamp": 1893456000}]}, "timestamp"),
        ({"embeds": [{"image": {"url": "a.png"}}]}, "image.url"),
        ({"avatar": "iVBORw0KGgo="}, "avatar"),
        ({"channel_types": ["0"]}, "channel_types"),
        ({"user_ids": None}, "user_ids"),
        ({"data": {"contnet": "Hi"}}, "data.contnet"),
        ({"name_localizations": {"de": "x"}, "nam": "x"}, "nam"),
    ],
)
def test_the_fake_server_wants_the_right_kind(data, place) -> None:
    """So a mistake of Phobos is an error in every test that makes it."""
    found = [name for name, _ in shapes.find_problems(data)]

    assert len(found) == 1
    assert found[0].endswith(place)


async def test_the_fake_server_looks_at_every_call(discord, rest) -> None:
    discord.reply_next({"id": "5"})  # Also where a test has an answer.

    with pytest.raises(errors.HTTPError, match=r"0\.id"):
        await rest.request("PATCH", "/guilds/1/channels", json=[{"id": 5}])


def test_the_fake_server_takes_what_discord_takes() -> None:
    good = {
        "permissions": [{"id": "5", "type": 1, "permission": True}],
        "permission_overwrites": [{"id": "5", "type": 0, "allow": "8"}],
        "attachments": [{"id": 0, "filename": "a.png"}, {"id": "77"}],
        "components": [{"type": 9, "id": 7, "accessory": {"id": 8}}],
        "name_localizations": {"de": "Name"},
        "integration_types_config": {"0": {"oauth2_install_params": {}}},
        "options": [{"max_value": 5, "min_value": 0.5, "choices": []}],
        "scheduled_start_time": "2030-01-02T03:04:05.678+02:00",
        "nonce": "a",
        "content": None,
        "media": {"url": "https://example.com/a.png", "attachment_id": "5"},
    }

    assert not [*shapes.find_problems(good)]


@pytest.mark.parametrize(
    ("name", "good", "bad"),
    [
        ("wait", "true", "True"),
        ("with_counts", "false", "0"),
        ("limit", "5", "5.0"),
        ("after", "123456789012345678", "<@5>"),
        ("before", "2030-01-02T03:04:05+00:00", "2030-01-02 03:04:05"),
        ("include_roles", "1,2", "[1, 2]"),
    ],
)
async def test_the_fake_server_wants_the_right_query(
    discord, rest, name, good, bad
) -> None:
    discord.reply_next([])
    await rest.request("GET", "/users/@me/guilds", query={name: good})
    with pytest.raises(errors.HTTPError, match=name):
        await rest.request("GET", "/users/@me/guilds", query={name: bad})
