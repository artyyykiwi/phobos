"""A role or a member of a REST call acts in the right server.

Neither says where it is from. So each test here is one place where they
can come from, with the JSON that Discord sends there.
"""

import pytest

from models import places
from models import recorder
from phobos import errors
from phobos import models


@pytest.mark.parametrize(
    ("data", "kind"),
    [
        ([places.ROLE], list[models.Role]),
        ([places.MEMBER], list[models.Member]),
    ],
)
async def test_a_list_is_from_the_server_that_somebody_asked_for(
    data, kind, decode, client
) -> None:
    (thing,) = decode(data, kind, places.HERE)

    await places.acts_in(places.HERE, thing, client)


@pytest.mark.parametrize(
    ("data", "kind"),
    [
        ([places.ROLE], list[models.Role]),
        ([places.MEMBER], list[models.Member]),
    ],
)
async def test_a_list_without_a_server_says_so(
    data, kind, decode, client
) -> None:
    (thing,) = decode(data, kind)

    await places.does_not_act(thing, client)


async def test_several_servers_in_one_list_keep_apart(decode, client) -> None:
    guilds = decode(
        [
            {"id": f"{places.HERE}", "roles": [places.ROLE]},
            {"id": f"{places.THERE}"},
        ],
        list[models.Guild],
    )

    for guild, guild_id in zip(
        guilds, (places.HERE, places.THERE), strict=True
    ):
        await guild.leave()
        assert client.last == ("leave_guild", guild_id)
    client.calls.clear()
    # Discord sends no roles here. If it ever does, nobody guesses.
    await places.does_not_act(guilds[0].roles[0], client)


async def test_a_server_wins_over_the_path_of_a_call(decode, client) -> None:
    guild = decode(
        {"id": f"{places.THERE}", "roles": [places.ROLE]},
        models.Guild,
        places.HERE,
    )

    await places.acts_in(places.THERE, guild.roles[0], client)


async def test_what_an_object_says_itself_wins_over_everything(
    decode, client
) -> None:
    party = {"id": "4", "name": "party", "guild_id": f"{places.THERE}"}
    (event,) = decode(
        [party], tuple[models.GuildScheduledEvent, ...], places.HERE
    )

    await event.delete()

    assert client.last == ("delete_guild_scheduled_event", places.THERE, 4)


async def test_a_template_by_its_code_knows_its_server(decode, client) -> None:
    raw = {"code": "abc", "name": "x", "source_guild_id": f"{places.HERE}"}
    template = decode(raw, models.GuildTemplate)

    await template.sync()

    assert client.last == ("sync_guild_template", places.HERE, "abc")


@pytest.mark.parametrize(
    "asked",
    [None, places.HERE],
    ids=["by its code", "in the list of a server"],
)
async def test_an_invite_leads_into_its_own_server(
    asked, decode, client
) -> None:
    invite = decode(
        {
            "code": "abc",
            "guild": {"id": f"{places.THERE}", "name": "x"},
            "channel": {"id": "10", "name": "x", "type": 0},
            # Discord sends only a part of each role here.
            "roles": [{"id": "5", "name": "Mods"}],
            "guild_scheduled_event": {"id": "4", "name": "party"},
        },
        models.Invite,
        asked,
    )

    await places.acts_in(places.THERE, invite.roles[0], client)
    await invite.guild_scheduled_event.delete()
    assert client.last == ("delete_guild_scheduled_event", places.THERE, 4)


async def test_several_invites_keep_apart(decode, client) -> None:
    invites = decode(
        [
            {
                "code": "abc",
                "guild": {"id": f"{guild_id}"},
                "roles": [{"id": "5", "name": "Mods"}],
            }
            for guild_id in (places.HERE, places.THERE)
        ],
        list[models.Invite],
    )

    await places.acts_in(places.HERE, invites[0].roles[0], client)
    await places.acts_in(places.THERE, invites[1].roles[0], client)


async def test_a_role_in_a_template_belongs_to_no_server(
    decode, client
) -> None:
    # Its ID is made up. In the real server it is another role.
    template = decode(
        {
            "code": "abc",
            "name": "x",
            "source_guild_id": f"{places.HERE}",
            "serialized_source_guild": {"name": "x", "roles": [places.ROLE]},
        },
        models.GuildTemplate,
        places.HERE,
    )

    await places.does_not_act(
        template.serialized_source_guild.roles[0], client
    )
    await template.sync()
    assert client.last == ("sync_guild_template", places.HERE, "abc")


async def test_someone_who_wants_to_come_to_an_event_is_in_its_server(
    decode, client
) -> None:
    (person,) = decode(
        [
            {
                "guild_scheduled_event_id": "4",
                "user": places.USER,
                "member": places.PARTIAL,
            }
        ],
        list[models.GuildScheduledEventUser],
        places.HERE,
    )

    await places.acts_in(places.HERE, person.member, client)


async def test_a_webhook_can_bring_news_from_another_server(
    decode, client
) -> None:
    (webhook,) = decode(
        [
            {
                "id": "13",
                "type": 2,
                "guild_id": f"{places.HERE}",
                "channel_id": "10",
                "source_guild": {
                    "id": f"{places.THERE}",
                    "roles": [places.ROLE],
                },
                "source_channel": {"id": "11", "name": "news"},
            }
        ],
        list[models.Webhook],
        places.HERE,
    )

    await places.acts_in(places.THERE, webhook.source_guild.roles[0], client)


async def test_the_accounts_of_a_person_are_from_other_servers(
    decode, client
) -> None:
    (connection,) = decode(
        [
            {
                "id": "x",
                "type": "twitch",
                "integrations": [
                    {
                        "id": "21",
                        "name": "a",
                        "guild": {"id": f"{places.THERE}"},
                    },
                    {"id": "22", "name": "b"},
                ],
            }
        ],
        list[models.Connection],
    )
    known, unknown = connection.integrations

    await known.delete()
    assert client.last == ("delete_guild_integration", places.THERE, 21)
    with pytest.raises(errors.NotConnectedError, match="Integration"):
        await unknown.delete()


async def test_the_parts_of_an_audit_log_are_from_its_server(
    decode, client
) -> None:
    log = decode(
        {
            "auto_moderation_rules": [{"id": "31", "name": "x"}],
            "guild_scheduled_events": [{"id": "32", "name": "x"}],
            "integrations": [{"id": "33", "name": "x"}],
            "audit_log_entries": [
                {
                    "id": "34",
                    "action_type": 25,
                    "changes": [
                        {"key": "$remove", "new_value": [places.ROLE]}
                    ],
                }
            ],
        },
        models.AuditLog,
        places.HERE,
    )

    await log.auto_moderation_rules[0].delete()
    assert client.last == ("delete_auto_moderation_rule", places.HERE, 31)
    await log.guild_scheduled_events[0].delete()
    assert client.last == ("delete_guild_scheduled_event", places.HERE, 32)
    await log.integrations[0].delete()
    assert client.last == ("delete_guild_integration", places.HERE, 33)
    await places.acts_in(
        places.HERE, log.audit_log_entries[0].removed_roles[0], client
    )


async def test_a_member_of_a_thread_says_that_it_does_not_know(
    decode, client
) -> None:
    # `GET /channels/{id}/thread-members` names no server at all.
    (person,) = decode(
        [{"id": "10", "user_id": "7", "member": places.MEMBER}],
        list[models.ThreadMember],
    )

    await places.does_not_act(person.member, client)
    member = models.connect(person.member, client, guild_id=places.HERE)
    await places.acts_in(places.HERE, member, client)


# What `connect` says.


async def test_connect_names_the_server_of_a_role(client) -> None:
    role = models.connect(models.Role(id=5), client, guild_id=places.HERE)

    await places.acts_in(places.HERE, role, client)


async def test_connect_needs_no_server_for_what_names_its_own(client) -> None:
    sticker = models.Sticker(id=8, guild_id=places.THERE)

    await models.connect(sticker, client, guild_id=places.HERE).delete()

    assert client.last == ("delete_guild_sticker", places.THERE, 8)


async def test_connect_again_keeps_the_server(read, client) -> None:
    event = read(
        "GUILD_ROLE_CREATE",
        {"guild_id": f"{places.HERE}", "role": places.ROLE},
    )
    other = recorder.Recorder()

    role = models.connect(event.role, other)

    await places.acts_in(places.HERE, role, other)
    assert client.calls == []
