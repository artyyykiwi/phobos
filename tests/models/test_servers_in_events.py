"""A role or a member in an event acts in the right server.

Neither says where it is from. So each test here is one place where they
can come from, with the JSON that Discord sends there.
"""

import pytest

from models import places
from phobos import errors
from phobos import models


async def test_a_new_server_is_the_server_of_all_that_is_in_it(
    read, client
) -> None:
    guild = read(
        "GUILD_CREATE",
        {
            "id": f"{places.HERE}",
            "roles": [places.ROLE],
            "members": [places.MEMBER],
            "stickers": [places.STICKER],
            "soundboard_sounds": [{"sound_id": "3", "name": "x"}],
            "guild_scheduled_events": [{"id": "4", "name": "party"}],
        },
    )

    await places.acts_in(places.HERE, guild.roles[0], client)
    await places.acts_in(places.HERE, guild.members[0], client)
    await guild.stickers[0].delete()
    assert client.last == ("delete_guild_sticker", places.HERE, 8)
    await guild.soundboard_sounds[0].delete()
    assert client.last == ("delete_guild_soundboard_sound", places.HERE, 3)
    await guild.guild_scheduled_events[0].delete()
    assert client.last == ("delete_guild_scheduled_event", places.HERE, 4)
    await guild.create_role(name="x")
    assert client.last == ("create_guild_role", places.HERE, {"name": "x"})


@pytest.mark.parametrize("name", ["GUILD_ROLE_CREATE", "GUILD_ROLE_UPDATE"])
async def test_an_event_about_a_role_names_the_server(
    name, read, client
) -> None:
    event = read(name, {"guild_id": f"{places.HERE}", "role": places.ROLE})

    await places.acts_in(places.HERE, event.role, client)


@pytest.mark.parametrize("name", ["GUILD_MEMBER_ADD", "GUILD_MEMBER_UPDATE"])
async def test_an_event_that_is_a_member_acts_in_its_own_server(
    name, read, client
) -> None:
    event = read(name, places.MEMBER | {"guild_id": f"{places.HERE}"})

    await places.acts_in(places.HERE, event, client)


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("MESSAGE_CREATE", places.message(member=places.PARTIAL)),
        (
            "MESSAGE_REACTION_ADD",
            {
                "user_id": "7",
                "channel_id": "10",
                "message_id": "9",
                "member": places.MEMBER,
            },
        ),
        (
            "TYPING_START",
            {
                "channel_id": "10",
                "user_id": "7",
                "timestamp": 1,
                "member": places.MEMBER,
            },
        ),
        ("VOICE_STATE_UPDATE", {"user_id": "7", "member": places.MEMBER}),
    ],
)
async def test_an_event_knows_the_server_of_the_member_in_it(
    name, data, read, client
) -> None:
    event = read(name, {"guild_id": f"{places.HERE}"} | data)

    await places.acts_in(places.HERE, event.member, client)


async def test_the_members_that_a_message_mentions_are_from_its_server(
    read, client
) -> None:
    event = read(
        "MESSAGE_CREATE",
        places.message(
            guild_id=f"{places.HERE}",
            mentions=[places.USER | {"member": places.PARTIAL}],
        ),
    )

    await places.acts_in(places.HERE, event.mentions[0].member, client)


async def test_a_chunk_of_members_names_the_server(read, client) -> None:
    event = read(
        "GUILD_MEMBERS_CHUNK",
        {
            "guild_id": f"{places.HERE}",
            "members": [places.MEMBER],
            "chunk_index": 0,
            "chunk_count": 1,
        },
    )

    await places.acts_in(places.HERE, event.members[0], client)


async def test_a_strange_presence_takes_no_method_away(read, client) -> None:
    game = {"name": "x", "type": 0, "created_at": "yesterday"}
    event = read(
        "GUILD_MEMBERS_CHUNK",
        {
            "guild_id": f"{places.HERE}",
            "members": [places.MEMBER],
            "presences": [{"user": {"id": "7"}, "activities": [game]}],
            "chunk_index": 0,
            "chunk_count": 1,
        },
    )

    assert event.presences[0].activities == ()  # It was left out.
    await places.acts_in(places.HERE, event.members[0], client)


async def test_new_people_in_a_thread_are_from_its_server(
    read, client
) -> None:
    event = read(
        "THREAD_MEMBERS_UPDATE",
        {
            "id": "10",
            "guild_id": f"{places.HERE}",
            "member_count": 2,
            "added_members": [{"user_id": "7", "member": places.MEMBER}],
        },
    )

    await places.acts_in(places.HERE, event.added_members[0].member, client)


@pytest.mark.parametrize(
    "where",
    [
        {"guild_id": f"{places.HERE}"},
        {"guild_id": f"{places.HERE}", "guild": {"id": f"{places.HERE}"}},
        {"guild": {"id": f"{places.HERE}"}},
    ],
)
async def test_a_command_gets_roles_and_members_of_its_server(
    where, read, client
) -> None:
    event = read(
        "INTERACTION_CREATE",
        {
            "id": "1",
            "application_id": "2",
            "type": 2,
            "token": "secret",
            "member": places.MEMBER,
            "data": {
                "id": "3",
                "name": "kick",
                "type": 1,
                "resolved": {
                    "users": {"7": places.USER},
                    "members": {"7": places.PARTIAL},
                    "roles": {"5": places.ROLE},
                    "messages": {"9": places.message()},
                },
            },
        }
        | where,
    )
    resolved = event.data.resolved

    await places.acts_in(places.HERE, event.member, client)
    await places.acts_in(places.HERE, resolved.members[7], client)
    await places.acts_in(places.HERE, resolved.roles[5], client)
    await resolved.messages[9].fetch_guild()
    assert client.last == ("get_guild", places.HERE)


async def test_a_command_in_a_direct_message_has_no_server(
    read, client
) -> None:
    event = read(
        "INTERACTION_CREATE",
        {
            "id": "1",
            "application_id": "2",
            "type": 2,
            "token": "secret",
            "user": places.USER,
            "data": {
                "id": "3",
                "name": "kick",
                "type": 1,
                "resolved": {"roles": {"5": places.ROLE}},
            },
        },
    )

    await places.does_not_act(event.data.resolved.roles[5], client)


async def test_a_change_in_the_audit_log_is_about_its_server(
    read, client
) -> None:
    event = read(
        "GUILD_AUDIT_LOG_ENTRY_CREATE",
        {
            "id": "1",
            "guild_id": f"{places.HERE}",
            "action_type": 25,
            "changes": [
                {"key": "$add", "new_value": [{"id": "5", "name": "Mods"}]}
            ],
        },
    )

    await places.acts_in(places.HERE, event.added_roles[0], client)


async def test_a_message_leads_to_its_server(read, client) -> None:
    here = {"guild_id": f"{places.HERE}"}
    there = {"guild_id": f"{places.THERE}", "channel_id": "11"}
    event = read(
        "MESSAGE_CREATE",
        places.message(
            **here,
            message_reference=here,
            referenced_message=places.message(
                message_reference=there, referenced_message=places.message()
            ),
        ),
    )
    direct = read("MESSAGE_CREATE", places.message())
    old = event.referenced_message

    await event.fetch_guild()
    assert client.last == ("get_guild", places.HERE)
    await old.fetch_guild()
    assert client.last == ("get_guild", places.HERE)
    await old.referenced_message.fetch_guild()
    assert client.last == ("get_guild", places.THERE)
    with pytest.raises(errors.NotConnectedError, match="its server"):
        await direct.fetch_guild()


# Messages that come from another server.


async def test_a_sticker_in_a_forward_can_be_from_anywhere(
    read, client
) -> None:
    event = read(
        "MESSAGE_CREATE",
        places.message(
            guild_id=f"{places.HERE}",
            member=places.PARTIAL,
            message_reference={
                "type": 1,
                "guild_id": f"{places.THERE}",
                "channel_id": "11",
                "message_id": "12",
            },
            message_snapshots=[{"message": {"stickers": [places.STICKER]}}],
        ),
    )

    await places.acts_in(places.HERE, event.member, client)
    with pytest.raises(errors.NotConnectedError, match="Sticker"):
        await event.message_snapshots[0].message.stickers[0].delete()


async def test_a_reply_points_to_a_message_of_the_same_server(
    read, client
) -> None:
    event = read(
        "MESSAGE_CREATE",
        places.message(
            guild_id=f"{places.HERE}",
            type=19,
            message_reference={
                "guild_id": f"{places.HERE}",
                "channel_id": "10",
                "message_id": "8",
            },
            referenced_message=places.message(
                mentions=[places.USER | {"member": places.PARTIAL}]
            ),
        ),
    )

    old = event.referenced_message
    await places.acts_in(places.HERE, old.mentions[0].member, client)


async def test_a_message_can_point_into_another_server(read, client) -> None:
    event = read(
        "MESSAGE_CREATE",
        places.message(
            guild_id=f"{places.HERE}",
            message_reference={
                "guild_id": f"{places.THERE}",
                "channel_id": "11",
            },
            referenced_message=places.message(
                mentions=[places.USER | {"member": places.PARTIAL}]
            ),
        ),
    )

    old = event.referenced_message
    await places.acts_in(places.THERE, old.mentions[0].member, client)


async def test_a_followed_channel_sends_answers_of_another_server(
    read, client
) -> None:
    # The copy still holds what somebody picked in the menu over there.
    event = read(
        "MESSAGE_CREATE",
        places.message(
            guild_id=f"{places.HERE}",
            flags=int(models.MessageFlags.IS_CROSSPOST),
            webhook_id="13",
            message_reference={
                "guild_id": f"{places.THERE}",
                "channel_id": "11",
            },
            interaction={
                "id": "1",
                "type": 2,
                "name": "x",
                "user": places.USER,
                "member": places.PARTIAL,
            },
            resolved={"roles": {"5": places.ROLE}},
        ),
    )

    assert event.interaction.member.guild_id == places.THERE
    await places.acts_in(places.THERE, event.resolved.roles[5], client)


async def test_a_sticker_in_a_message_can_be_from_anywhere(
    read, client
) -> None:
    event = read(
        "MESSAGE_CREATE",
        places.message(guild_id=f"{places.HERE}", stickers=[places.STICKER]),
    )
    with pytest.raises(errors.NotConnectedError, match="Sticker"):
        await event.stickers[0].delete()

    event = read(
        "MESSAGE_CREATE",
        places.message(
            guild_id=f"{places.HERE}",
            stickers=[places.STICKER | {"guild_id": f"{places.THERE}"}],
        ),
    )
    await event.stickers[0].delete()
    assert client.last == ("delete_guild_sticker", places.THERE, 8)


async def test_an_app_in_a_message_has_a_server_of_its_own(
    read, client
) -> None:
    event = read(
        "MESSAGE_CREATE",
        places.message(
            guild_id=f"{places.HERE}",
            member=places.PARTIAL,
            application={
                "id": "2",
                "name": "x",
                "guild": {"id": f"{places.THERE}", "roles": [places.ROLE]},
            },
        ),
    )

    await places.acts_in(
        places.THERE, event.application.guild.roles[0], client
    )
    await places.acts_in(places.HERE, event.member, client)
