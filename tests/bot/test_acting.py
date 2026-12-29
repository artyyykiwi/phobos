"""Objects from Discord act, wherever a program gets them from."""

import asyncio
import gc
import json
import weakref

import pytest

import fake_discord
from phobos import bot
from phobos import cache
from phobos import endpoint
from phobos import errors
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import restful
from phobos import sharding

TOKEN = "fake-token"
ROLE = {"id": "50", "name": "Mods", "permissions": "0", "position": 1}
MEMBER = {
    "user": {"id": "7", "username": "ada"},
    "roles": [],
    "joined_at": "2026-12-26T00:00:00+00:00",
}
GUILD = {"id": "20", "name": "Home", "roles": [ROLE], "members": [MEMBER]}


def seen(api: fake_discord.FakeREST) -> list[tuple[str, str, object]]:
    """Returns every call except those of a bot that starts."""
    return [
        (call.method, call.path, call.json)
        for call in api.calls
        if not call.path.startswith(("/applications/", "/gateway/"))
    ]


def reason_of(call) -> str | None:
    return call.headers.get("X-Audit-Log-Reason")


async def test_a_handler_of_a_bot_does_everything_with_methods(room) -> None:
    app = room.make_bot()
    done = asyncio.Event()
    texts: list[str] = []

    @app.listen()
    async def welcome(event: events.GuildCreate) -> None:
        role = await event.create_role(
            name="Mods", hoist=True, reason="More help"
        )
        member = event.members[0]
        await member.add_role(role)
        await role.edit(name="Helpers")
        await member.ban(reason="spam", delete_message_seconds=3600)
        done.set()

    @app.listen()
    async def answer(event: events.MessageCreate) -> None:
        if event.author.bot:
            return
        await event.reply("to you")
        sent = await event.respond("to all")
        await sent.react("x")
        room.api.reply_next({"id": "5", "type": 0})
        channel = await event.fetch_channel()
        async for message in channel.history(most=100):
            texts.append(message.content)
        done.set()

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        room.api.reply_next(ROLE, None, ROLE, None)
        await room.discord.send("GUILD_CREATE", GUILD)
        await asyncio.wait_for(done.wait(), 5)
        done.clear()
        made, given, changed, banned = room.api.calls[-4:]
        await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
        await asyncio.wait_for(done.wait(), 5)

    assert (made.method, made.path) == ("POST", "/guilds/20/roles")
    assert made.json == {"name": "Mods", "hoist": True}
    assert reason_of(made) == "More%20help"
    assert given.method == "PUT"
    assert given.path == "/guilds/20/members/7/roles/50"
    # The role came from a call, and that call was about this server.
    assert changed.path == "/guilds/20/roles/50"
    assert changed.json == {"name": "Helpers"}
    assert (banned.method, banned.path) == ("PUT", "/guilds/20/bans/7")
    assert banned.json == {"delete_message_seconds": 3600}
    assert reason_of(banned) == "spam"
    assert room.said() == ["hello", "to you", "to all"]
    assert texts == ["to all", "to you", "hello"]
    reply, sent = room.api.channels[5][1:]
    assert reply["message_reference"]["message_id"]
    assert "message_reference" not in sent
    assert room.api.reactions == [(int(sent["id"]), "x")]


async def test_a_gateway_and_rest_are_enough_without_a_bot(room) -> None:
    async with (
        restful.RESTClient(TOKEN, url=room.api.url) as rest,
        gateway.GatewayClient(
            TOKEN,
            intents=intents.Intents.GUILD_MEMBERS,
            url=room.discord.url,
            rest=rest,
        ) as client,
    ):
        room.api.reply_next(None)
        await room.discord.send(
            "GUILD_MEMBER_ADD", MEMBER | {"guild_id": "20"}
        )
        async for event in client:
            if isinstance(event, events.GuildMemberAdd):
                await event.add_role(50)
                break

    assert seen(room.api) == [("PUT", "/guilds/20/members/7/roles/50", None)]


async def test_a_gateway_alone_works_as_before_and_only_acting_raises(
    room,
) -> None:
    async with gateway.GatewayClient(
        TOKEN, intents=intents.Intents.GUILDS, url=room.discord.url
    ) as client:
        await room.discord.send("GUILD_CREATE", GUILD)
        async for event in client:
            if isinstance(event, events.GuildCreate):
                break

        assert event.name == "Home"
        with pytest.raises(errors.NotConnectedError, match="rest="):
            await event.leave()


async def test_every_shard_brings_objects_that_can_act(room) -> None:
    async with (
        restful.RESTClient(TOKEN, url=room.api.url) as rest,
        sharding.ShardedGateway(
            TOKEN,
            intents=intents.Intents.GUILDS,
            count=2,
            max_concurrency=2,
            url=room.discord.url,
            rest=rest,
        ) as many,
    ):
        await fake_discord.until(lambda: len(room.discord.sessions) == 2)
        for shard in (0, 1):
            session = room.discord.find_session(shard)
            await session.send("GUILD_CREATE", {"id": f"{shard + 1}"})
        left = 0
        async for event in many:
            if isinstance(event, events.GuildCreate):
                room.api.reply_next(None)
                await event.leave()
                left += 1
            if left == 2:
                break

    assert sorted(path for _, path, _ in seen(room.api)) == [
        "/users/@me/guilds/1",
        "/users/@me/guilds/2",
    ]


async def test_a_bot_gives_its_client_to_all_shards(room) -> None:
    many = sharding.ShardedGateway(
        TOKEN,
        intents=intents.Intents.GUILDS,
        count=2,
        max_concurrency=2,
        url=room.discord.url,
    )
    app = bot.Bot(
        TOKEN,
        gateway_client=many,
        rest_client=restful.RESTClient(TOKEN, url=room.api.url),
    )
    left: list[int] = []

    @app.listen()
    async def leave(event: events.GuildCreate) -> None:
        room.api.reply_next(None)
        await event.leave()
        left.append(event.id)

    async with room.running(app):
        await fake_discord.until(lambda: len(room.discord.sessions) == 2)
        await room.discord.find_session(1).send("GUILD_CREATE", {"id": "1"})
        await fake_discord.until(lambda: left)

    assert ("DELETE", "/users/@me/guilds/1", None) in seen(room.api)


async def test_a_bot_keeps_the_client_that_a_gateway_already_has(
    room,
) -> None:
    other = restful.RESTClient(TOKEN, url=room.api.url)
    client = gateway.GatewayClient(
        TOKEN,
        intents=intents.Intents.GUILDS,
        url=room.discord.url,
        rest=other,
    )

    app = bot.Bot(TOKEN, gateway_client=client)

    assert client.rest is other
    assert app.rest is not other


async def test_an_interaction_over_http_can_act(room) -> None:
    sender = fake_discord.FakeSender()
    done = asyncio.Event()

    async def kick(event: events.InteractionCreate) -> None:
        assert event.member is not None
        await event.member.kick(reason="asked")
        done.set()

    async with (
        restful.RESTClient(TOKEN, url=room.api.url) as rest,
        endpoint.InteractionEndpoint(
            sender.public_key, kick, rest=rest
        ) as door,
    ):
        room.api.reply_next(None)
        body = json.dumps(
            {
                "id": "1",
                "application_id": "2",
                "type": 2,
                "token": "a-token",
                "guild_id": "20",
                "member": MEMBER,
                "data": {"id": "3", "name": "kick", "type": 1},
            }
        ).encode()
        now = "1798281600"
        status, _ = await door.handle(body, sender.sign(body, now), now)
        await asyncio.wait_for(done.wait(), 5)

    assert status == 202
    assert seen(room.api) == [("DELETE", "/guilds/20/members/7", None)]


async def test_a_webhook_event_can_act(room) -> None:
    sender = fake_discord.FakeSender()
    done = asyncio.Event()

    async def welcome(event: events.Event) -> None:
        assert isinstance(event, events.ApplicationAuthorized)
        assert event.guild is not None
        await event.guild.create_role(name="Mods")
        done.set()

    async with (
        restful.RESTClient(TOKEN, url=room.api.url) as rest,
        endpoint.WebhookEventEndpoint(
            sender.public_key, welcome, rest=rest
        ) as door,
    ):
        room.api.reply_next(ROLE)
        body = json.dumps(
            {
                "version": 1,
                "application_id": "2",
                "type": 1,
                "event": {
                    "type": "APPLICATION_AUTHORIZED",
                    "timestamp": "2026-12-26T00:00:00",
                    "data": {
                        "user": MEMBER["user"],
                        "scopes": [],
                        "guild": {"id": "20", "name": "Home"},
                    },
                },
            }
        ).encode()
        now = "1798281600"
        status, _ = await door.handle(body, sender.sign(body, now), now)
        await asyncio.wait_for(done.wait(), 5)

    assert status == 204
    assert seen(room.api) == [("POST", "/guilds/20/roles", {"name": "Mods"})]


async def test_objects_from_the_cache_can_act(room) -> None:
    app = room.make_bot(
        intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS
    )
    kept = cache.Cache(members=True)
    app.add_listener(kept)

    async with room.running(app):
        await room.discord.send("GUILD_CREATE", GUILD)
        await room.discord.send(
            "GUILD_ROLE_UPDATE",
            {"guild_id": "20", "role": ROLE | {"name": "Helpers"}},
        )
        # This event is a member and more, so the cache copies it.
        await room.discord.send(
            "GUILD_MEMBER_UPDATE", MEMBER | {"guild_id": "20", "nick": "a"}
        )
        # And this one changes a member that is there already.
        await room.discord.send("USER_UPDATE", {"id": "7", "username": "ada2"})
        await fake_discord.until(
            lambda: 20 in kept.members and kept.members[20][7].nick == "a"
        )
        room.api.reply_next(None, None, None)
        await kept.guilds[20].leave()
        await kept.roles[50].delete()
        await kept.members[20][7].kick()

    assert [path for _, path, _ in seen(room.api)][-3:] == [
        "/users/@me/guilds/20",
        "/guilds/20/roles/50",
        "/guilds/20/members/7",
    ]


async def test_a_command_gets_a_member_that_can_act(room) -> None:
    app = room.make_bot(prefix="!")

    @app.command()
    async def kick(
        context: interactions.Context, member: models.Member, reason: str = ""
    ) -> None:
        """Kick someone."""
        await member.kick(reason=reason or None)
        await context.respond(f"{member.display_name} is gone.")

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await fake_discord.until(room.uploads)
        room.api.reply_next(None)
        answer = await room.do(ada.use("kick", member="7", reason="spam"))
        slash = room.api.calls[-2]
        room.api.reply_next(None)
        await room.discord.send(
            "MESSAGE_CREATE",
            ada.write("!kick <@8>")
            | {
                "mentions": [
                    {"id": "8", "username": "bob", "member": {"roles": []}}
                ]
            },
        )
        await fake_discord.until(lambda: len(room.said()) == 2)

    assert answer["message"]["content"] == "person7 is gone."
    assert (slash.method, slash.path) == ("DELETE", "/guilds/20/members/7")
    assert reason_of(slash) == "spam"
    assert room.said() == ["!kick <@8>", "bob is gone."]
    assert ("DELETE", "/guilds/20/members/8", None) in seen(room.api)


async def test_a_command_can_change_its_server_and_its_person(room) -> None:
    app = room.make_bot(prefix="!")

    @app.command()
    async def team(context: interactions.Context, name: str) -> None:
        """Make a role, and take it."""
        guild = await context.fetch_guild()
        role = await guild.create_role(name=name)
        assert context.member is not None
        await context.member.add_role(role)
        await context.respond(f"{guild.name} has a role.")

    ada = fake_discord.FakePerson(room.api)
    answers = ({"id": "20", "name": "Home"}, ROLE, None)
    async with room.running(app):
        await fake_discord.until(room.uploads)
        room.api.reply_next(*answers)
        answer = await room.do(ada.use("team", name="Red"))
        room.api.reply_next(*answers)
        await room.discord.send("MESSAGE_CREATE", ada.write("!team Red"))
        await fake_discord.until(lambda: len(room.said()) == 2)

    assert answer["message"]["content"] == "Home has a role."
    assert room.said() == ["!team Red", "Home has a role."]
    done = [
        ("GET", "/guilds/20", None),
        ("POST", "/guilds/20/roles", {"name": "Red"}),
        ("PUT", f"/guilds/20/members/{ada.id}/roles/50", None),
    ]
    assert [call for call in seen(room.api) if "guilds" in call[1]] == done * 2


async def test_a_right_click_brings_objects_that_can_act(room) -> None:
    app = room.make_bot()

    @app.message_command("Pin")
    async def pin(
        context: interactions.Context, message: models.Message
    ) -> None:
        await message.pin()
        await (await message.fetch_guild()).ban(message.author)
        await context.respond("ok")

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await fake_discord.until(room.uploads)
        room.api.reply_next(None, {"id": "20"}, None)
        target = ada.write("look")
        await room.do(ada.right_click("Pin", 3, target))

    path = f"/channels/5/messages/pins/{target['id']}"
    assert ("PUT", path, None) in seen(room.api)
    assert f"/guilds/20/bans/{ada.id}" in [each[1] for each in seen(room.api)]


# Several clients, and clients that are closed.


async def test_two_bots_in_one_program_use_their_own_clients(room) -> None:
    async with fake_discord.FakeREST() as other:
        apps = [
            bot.Bot(
                TOKEN,
                gateway_client=gateway.GatewayClient(
                    TOKEN,
                    intents=intents.Intents.GUILDS,
                    url=room.discord.url,
                ),
                rest_client=restful.RESTClient(TOKEN, url=api.url),
            )
            for api in (room.api, other)
        ]
        left: list[int] = []

        async def leave(event: events.GuildCreate) -> None:
            await event.leave()
            left.append(event.id)

        for app in apps:
            app.listen()(leave)
        async with room.running(apps[0]), room.running(apps[1]):
            first, second = room.discord.sessions
            room.api.reply_next(None)
            other.reply_next(None)
            await asyncio.gather(
                first.send("GUILD_CREATE", {"id": "1"}),
                second.send("GUILD_CREATE", {"id": "2"}),
            )
            await fake_discord.until(lambda: len(left) == 2)

        assert ("DELETE", "/users/@me/guilds/1", None) in seen(room.api)
        assert ("DELETE", "/users/@me/guilds/2", None) in seen(other)
        assert len(seen(other)) == 1


async def test_an_object_of_a_closed_client_says_the_usual(room) -> None:
    async with restful.RESTClient(TOKEN, url=room.api.url) as rest:
        room.api.reply_next({"id": "20", "name": "Home"})
        guild = await rest.get_guild(20)

    with pytest.raises(errors.NotConnectedError, match="async with"):
        await guild.leave()


async def test_a_client_and_its_objects_are_freed_together(room) -> None:
    async def work() -> weakref.ref[restful.RESTClient]:
        async with restful.RESTClient(TOKEN, url=room.api.url) as rest:
            room.api.reply_next([ROLE])
            (role,) = await rest.get_guild_roles(20)
            assert role.guild_id == 20
            return weakref.ref(rest)

    client = await work()
    gc.collect()

    assert client() is None


async def test_what_goes_back_to_discord_has_no_trace_of_the_client(
    room,
) -> None:
    async with restful.RESTClient(TOKEN, url=room.api.url) as rest:
        room.api.reply_next(
            {
                "id": "1",
                "channel_id": "5",
                "author": {"id": "9", "username": "x"},
                "components": [
                    {
                        "type": 1,
                        "components": [
                            {"type": 2, "style": 5, "url": "https://a.b"}
                        ],
                    }
                ],
            }
        )
        old = await rest.get_channel_message(5, 1)
        await old.respond(
            layouts.Message(content="again", components=old.components)
        )

    sent = json.dumps(room.api.calls[-1].json)
    assert "origin" not in sent
    assert "client" not in sent
