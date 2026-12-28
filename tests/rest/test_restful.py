"""REST calls reach Discord, stay within its limits, and fail loudly."""

import asyncio
from collections.abc import AsyncIterator, Callable
import itertools
import logging
import pathlib
import time
import tomllib

import msgspec
import pytest

from fake_discord import rest as fake_rest
from models import variables
import phobos
from phobos import errors
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import restful
from phobos.restful import transport

APP = 9
ONE_TIME = models.Secret("one-time")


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
def quick(monkeypatch) -> None:
    """Shortens the pauses between tries, but keeps their number."""
    monkeypatch.setattr(transport, "PAUSES", (0.01, 0.01, 0.01))


async def until(condition: Callable[[], object]) -> None:
    """Waits until something is true. The server ends a test that hangs."""
    while not condition():
        await asyncio.sleep(0.001)


# Sending and changing messages.


async def test_a_message_arrives(discord, rest) -> None:
    message = await rest.send_message(5, "Hello!")

    assert isinstance(message, models.Message)
    assert message.content == "Hello!"
    assert message.channel_id == 5
    assert discord.channels[5][0]["content"] == "Hello!"
    call = discord.calls[0]
    assert call.headers["Authorization"] == f"Bot {fake_rest.TOKEN}"
    assert call.headers["Content-Type"] == "application/json"


async def test_the_user_agent_names_the_project_and_its_version(
    discord, rest
) -> None:
    await rest.send_message(5, "Hello!")

    project = pathlib.Path(__file__).parents[2] / "pyproject.toml"
    text = project.read_text(encoding="utf-8")
    version = tomllib.loads(text)["project"]["version"]
    agent = discord.calls[0].headers["User-Agent"]
    assert agent.startswith("DiscordBot (https://")
    assert agent.endswith(f", {version})")


async def test_a_copy_without_an_installation_names_its_version_too(
    discord, monkeypatch
) -> None:
    monkeypatch.setattr(phobos, "__version__", "7.8.9")

    async with restful.RESTClient(fake_rest.TOKEN, url=discord.url) as rest:
        await rest.send_message(5, "Hello!")

    assert discord.calls[0].headers["User-Agent"].endswith(", 7.8.9)")


async def test_repeated_text_pings_nobody_but_people(discord, rest) -> None:
    text = "@everyone @here <@&5> <@6>"
    embed = layouts.Message(content=text, embeds=[layouts.Embed(title="x")])
    layout = layouts.layout(layouts.text(text))

    message = await rest.send_message(1, text)
    await rest.send(1, embed)
    await rest.send(1, layout)
    await rest.edit_message(1, message.id, text)
    await rest.create_answer(1, ONE_TIME, 4, text)
    await rest.create_answer(2, models.Secret("two"), 7, layout)
    await rest.edit_answer(APP, ONE_TIME, text)
    await rest.send_follow_up(APP, ONE_TIME, text)
    async with restful.WebhookClient(discord.webhook_url) as hook:
        await hook.send(text)

    assert discord.pings == ["users:6"] * 9


async def test_a_message_can_ask_for_more_pings(discord, rest) -> None:
    mentions = layouts.Mentions(everyone=True, roles=[5])
    await rest.send(
        1, layouts.Message(content="@everyone <@&5>", mentions=mentions)
    )

    assert discord.pings == ["roles:5", "everyone"]


async def test_files_arrive_as_files_and_the_data_as_text(
    discord, rest
) -> None:
    report = layouts.Message(
        content="This week",
        embeds=[layouts.Embed(image="attachment://größe.png")],
        files=[
            layouts.File(name="größe.png", data=b"\x89PNG"),
            layouts.File(name="notes.txt", data=b"", description="Notes"),
        ],
    )

    message = await rest.send(5, report)

    call = discord.calls[0]
    assert {name: file.filename for name, file in call.files.items()} == {
        "files[0]": "größe.png",
        "files[1]": "notes.txt",
    }
    assert call.files["files[0]"].data == b"\x89PNG"
    assert list(call.fields) == ["payload_json"]
    assert call.json["content"] == "This week"
    assert [file.filename for file in message.attachments] == [
        "größe.png",
        "notes.txt",
    ]
    assert message.attachments[1].description == "Notes"


async def test_too_large_raises_before_anything_is_sent(discord, rest) -> None:
    message = layouts.Message(
        content="x" * 2100, embeds=[layouts.Embed(title="x" * 300)]
    )

    sends = [
        rest.send(1, message),
        rest.send_message(1, "x" * 2100),
        rest.edit_message(1, 2, message),
        rest.create_answer(1, ONE_TIME, 4, message),
        rest.edit_answer(APP, ONE_TIME, message),
        rest.send_follow_up(APP, ONE_TIME, message),
    ]
    for send in sends:
        with pytest.raises(errors.InvalidMessageError, match="content: 2100"):
            await send
    async with restful.WebhookClient(discord.webhook_url) as hook:
        with pytest.raises(errors.InvalidMessageError, match="embed title"):
            await hook.send(message)
    assert discord.calls == []


async def test_an_edited_message_looks_like_the_new_one(discord, rest) -> None:
    old = await rest.send(
        5,
        layouts.Message(
            content="Delete it?",
            files=[layouts.File(name="old.txt", data=b"1")],
            components=[
                layouts.row(models.Button(custom_id="yes", label="Yes"))
            ],
        ),
    )

    new = await rest.edit_message(5, old.id, "Deleted.")

    assert (new.id, new.content) == (old.id, "Deleted.")
    assert new.components == ()
    assert new.attachments == ()
    layout = layouts.layout(
        layouts.picture("attachment://new.png"),
        files=[layouts.File(name="new.png", data=b"2")],
    )
    newest = await rest.edit_message(5, old.id, layout)
    assert newest.content == ""
    assert [file.filename for file in newest.attachments] == ["new.png"]


async def test_delete_react_and_thread(discord, rest) -> None:
    message = await rest.send_message(5, "Hello!")

    await rest.react(5, message.id, "👍")
    await rest.react(5, message.id, "#️⃣")
    await rest.react(5, message.id, "phobos:123")
    thread = await rest.start_thread(5, message.id, "Questions")
    await rest.delete_message(5, message.id)

    emojis = [emoji for _, emoji in discord.reactions]
    assert emojis == ["👍", "#️⃣", "phobos:123"]
    assert isinstance(thread, models.Channel)
    assert thread.type is models.ChannelType.PUBLIC_THREAD
    assert thread.name == "Questions"
    assert discord.channels[5] == []


async def test_commands_are_replaced_as_a_whole(discord, rest) -> None:
    play = {"name": "play", "description": "Play a song", "nsfw": None}

    await rest.set_commands(APP, [play])

    assert discord.commands == [play]
    assert discord.calls[0].path == "/applications/9/commands"


async def test_the_command_of_an_activity_goes_back_as_it_was(
    discord, rest
) -> None:
    launch = {
        "id": "7",
        "type": 4,
        "name": "launch",
        "name_localizations": {"de": "starten"},
        "description": "Open the game",
        "default_member_permissions": "0",
        "contexts": [0, 1],
        "integration_types": [0],
        "handler": 2,
    }
    # Discord decides these, so they do not go back.
    discord.commands = [
        {"id": "8", "name": "old", "description": "Old"},
        launch | {"application_id": "9", "version": "3"},
    ]
    play = {"name": "play", "description": "Play a song"}

    await rest.set_commands(APP, [play])

    assert discord.commands == [play, launch]
    assert [call.method for call in discord.calls] == ["PUT", "GET", "PUT"]


async def test_other_problems_with_the_commands_raise_at_once(
    discord, rest
) -> None:
    discord.refuse_next(400, 50035, "Invalid Form Body")
    with pytest.raises(errors.HTTPError, match="50035"):
        await rest.set_commands(APP, [])
    assert len(discord.calls) == 1

    # Somebody has deleted the command of the activity in between.
    discord.refuse_next(400, 50240, "You cannot remove this command")
    with pytest.raises(errors.HTTPError, match="50240"):
        await rest.set_commands(APP, [])
    assert [call.method for call in discord.calls] == ["PUT", "PUT", "GET"]


async def test_a_reply_names_its_message_and_pings_nobody(
    discord, rest
) -> None:
    question = await rest.send_message(5, "Who is there?")

    reply = await rest.send(5, "Me", reply_to=question.id)
    lost = await rest.send(5, "Too late", reply_to=404)
    await rest.send(6, "Not in this channel", reply_to=question.id)

    first, second, third, fourth = [*discord.channels[5], *discord.channels[6]]
    assert "message_reference" not in first
    assert second["id"] == str(reply.id)
    assert second["message_reference"] == {"message_id": str(question.id)}
    assert third["id"] == str(lost.id)
    assert "message_reference" not in third
    assert "message_reference" not in fourth
    assert discord.pings == []


async def test_only_named_people_get_a_ping(discord, rest) -> None:
    mentions = layouts.Mentions(users=[6, 6])

    await rest.send(
        5, layouts.Message(content="<@6> <@7> @here", mentions=mentions)
    )

    assert discord.pings == ["users:6"]


async def test_typing_is_shown(discord, rest) -> None:
    await rest.show_typing(5)

    assert discord.typing == [5]
    assert discord.calls[0].path == "/channels/5/typing"


async def test_a_direct_message_reaches_one_person(
    discord, rest, quick
) -> None:
    discord.drop_next(after=True)  # So the client asks again.

    channel = await rest.open_direct_message(7)
    await rest.send_message(channel.id, "Only for you")

    assert channel.type is models.ChannelType.DM
    assert discord.direct == {7: channel.id}
    assert discord.calls[0].json == {"recipient_id": "7"}
    assert discord.channels[channel.id][0]["content"] == "Only for you"


async def test_a_closed_direct_message_raises(discord, rest) -> None:
    discord.closed.add(7)
    channel = await rest.open_direct_message(7)

    with pytest.raises(errors.ForbiddenError) as raised:
        await rest.send_message(channel.id, "Only for you")

    assert raised.value.code == 50007


async def test_the_permissions_of_a_member_come_as_flags(
    discord, rest
) -> None:
    wanted = (
        permissions.Permissions.BAN_MEMBERS
        | permissions.Permissions.BYPASS_SLOWMODE
    )
    discord.permissions[5, 7] = int(wanted) | 1 << 60  # One is unknown.

    found = await rest.fetch_permissions(5, 7)

    assert found.allows(wanted)
    assert not found.allows(permissions.Permissions.KICK_MEMBERS)
    assert discord.calls[0].path == "/channels/5/permissions/member/7"
    with pytest.raises(errors.NotFoundError):
        await rest.fetch_permissions(5, 8)


# Calls that Phobos does not know.


async def test_request_reaches_every_call(discord, rest) -> None:
    empty = await rest.request("PUT", "/guilds/1/bans/2", reason="Späm\n")
    raw = await rest.request("GET", "/users/@me")
    await rest.request(
        "POST",
        "/guilds/1/stickers",
        json={"name": "cat"},
        files={"file": layouts.File(name="cat.png", data=b"\x89PNG")},
    )

    assert empty == b""
    assert models.decode(raw, models.User).username == "phobos"
    ban, _, sticker = discord.calls
    assert ban.headers["X-Audit-Log-Reason"] == "Sp%C3%A4m%0A"
    assert sticker.files["file"].filename == "cat.png"
    assert sticker.json == {"name": "cat"}


async def test_request_sends_a_query(discord, rest) -> None:
    discord.fill(5, 3)

    raw = await rest.request("GET", "/channels/5/messages", query={"limit": 2})

    assert len(msgspec.json.decode(raw)) == 2
    assert discord.calls[0].query == {"limit": "2"}


async def test_a_query_may_say_yes_or_no(discord, rest) -> None:
    await rest.request(
        "GET", "/users/@me", query={"with_counts": True, "compact": False}
    )

    query = discord.calls[0].query
    assert query == {"with_counts": "true", "compact": "false"}


# Long lists.


async def test_history_asks_for_the_next_page_only_when_needed(
    discord, rest
) -> None:
    discord.fill(5, 250)

    first = [int(m.content) async for m in rest.history(5, most=1000)]
    assert first == list(range(250, 0, -1))
    assert len(discord.calls) == 3

    discord.calls.clear()
    async for message in rest.history(5, most=1000):
        if message.content == "249":
            break
    assert len(discord.calls) == 1


async def test_history_asks_only_for_what_it_returns(discord, rest) -> None:
    discord.fill(5, 300)

    messages = [message async for message in rest.history(5, most=150)]
    assert len(messages) == 150
    assert [call.query["limit"] for call in discord.calls] == ["100", "50"]

    everything = [message async for message in rest.history(5)]
    assert len(everything) == 300
    assert [message async for message in rest.history(5, most=0)] == []


# Answers to interactions.


async def test_an_interaction_is_answered(discord, rest) -> None:
    await rest.create_answer(1, ONE_TIME, 5, private=True)
    edited = await rest.edit_answer(APP, ONE_TIME, "Done")
    extra = await rest.send_follow_up(APP, ONE_TIME, "More", private=True)

    first, second, third = discord.calls
    assert first.path == "/interactions/1/one-time/callback"
    assert first.json == {"type": 5, "data": {"flags": 64}}
    assert second.path == "/webhooks/9/one-time/messages/@original"
    assert third.json["flags"] == 64
    assert isinstance(edited, models.Message)
    assert edited.content == "Done"
    assert isinstance(extra, models.Message)
    assert extra.content == "More"


async def test_a_later_answer_can_change_too(discord, rest) -> None:
    await rest.create_answer(1, ONE_TIME, 4, "One")
    extra = await rest.send_follow_up(APP, ONE_TIME, "Two")

    edited = await rest.edit_answer(
        APP, ONE_TIME, "Three", message_id=extra.id
    )

    assert edited.id == extra.id
    assert discord.channels[0][0]["content"] == "Three"
    assert discord.answers["one-time"]["message"]["content"] == "One"


async def test_an_answer_can_be_deleted_also_twice(discord, rest) -> None:
    await rest.create_answer(1, ONE_TIME, 5)
    discord.drop_next(after=True)  # So the client asks again.

    await rest.delete_answer(APP, ONE_TIME)

    assert discord.answers["one-time"]["message"] is None
    assert [call.method for call in discord.calls[1:]] == ["DELETE"] * 2
    assert discord.calls[1].path == "/webhooks/9/one-time/messages/@original"


async def test_each_answer_can_be_read_and_deleted_alone(
    discord, rest
) -> None:
    await rest.create_answer(1, ONE_TIME, 4, "One")
    extra = await rest.send_follow_up(APP, ONE_TIME, "Two", private=True)

    first = await rest.get_answer(APP, ONE_TIME)
    second = await rest.get_answer(APP, ONE_TIME, message_id=extra.id)
    assert (first.content, second.content) == ("One", "Two")
    await rest.delete_answer(APP, ONE_TIME, message_id=extra.id)
    assert discord.channels[0] == []
    assert discord.answers["one-time"]["message"]["content"] == "One"
    for call in (rest.get_answer, rest.edit_answer):
        words = ("Three",) if call == rest.edit_answer else ()
        with pytest.raises(errors.NotFoundError):
            await call(APP, ONE_TIME, *words, message_id=extra.id)

    place = "/webhooks/9/one-time/messages"
    assert [(call.method, call.path) for call in discord.calls[2:5]] == [
        ("GET", f"{place}/@original"),
        ("GET", f"{place}/{extra.id}"),
        ("DELETE", f"{place}/{extra.id}"),
    ]
    # The token of the bot has no business there.
    assert not any("Authorization" in call.headers for call in discord.calls)


async def test_the_end_of_an_interaction_says_nothing_about_the_bot(
    discord, rest
) -> None:
    await rest.create_answer(1, ONE_TIME, 4, "One")
    discord.ended.add("one-time")

    for call in (
        rest.get_answer(APP, ONE_TIME),
        rest.get_answer(APP, ONE_TIME, message_id=7),
        rest.edit_answer(APP, ONE_TIME, "Two"),
        rest.delete_answer(APP, ONE_TIME),
        rest.delete_answer(APP, ONE_TIME, message_id=7),
        rest.send_follow_up(APP, ONE_TIME, "Two"),
    ):
        with pytest.raises(errors.UnauthorizedError) as caught:
            await call
        text = str(caught.value)
        assert (caught.value.status, caught.value.code) == (401, 50027)
        assert "works for 15 minutes" in text
        assert "RESTClient.send" in text
        assert "one-time" not in text

    # After a 401 for the bot, every other call would be refused here.
    await rest.send(5, "Still here")


async def test_every_kind_of_first_answer(discord, rest) -> None:
    file = layouts.File(name="a.txt", data=b"1")
    parts = [{"type": 10, "content": "Why?"}]
    form = {"title": "Report", "custom_id": "x", "components": parts}
    tokens = [models.Secret(f"t{number}") for number in range(5)]

    await rest.create_answer(1, tokens[0], 6)
    await rest.create_answer(1, tokens[1], 9, form)
    await rest.create_answer(1, tokens[2], 7, "Changed")
    await rest.create_answer(
        1, tokens[3], 4, layouts.Message(files=[file]), private=True
    )
    await rest.create_answer(
        1, tokens[4], 4, layouts.layout(layouts.text("x")), private=True
    )

    sent = [call.json for call in discord.calls]
    assert sent[0] == {"type": 6}
    assert sent[1] == {"type": 9, "data": form}
    # An update empties what it does not name, so old buttons go away.
    assert sent[2]["data"]["components"] == []
    assert "components" not in sent[3]["data"]
    assert sent[3]["data"]["flags"] == 64
    assert discord.calls[3].files["files[0]"].data == b"1"
    assert sent[4]["data"]["flags"] == 1 << 15 | 64


@pytest.mark.parametrize("kind", [4, 5, 7, 8, 9])
@pytest.mark.parametrize(
    "data", [{"content": "secret"}, models.TextDisplay(content="secret")]
)
async def test_a_private_answer_is_private_or_not_sent(
    discord, rest, kind, data
) -> None:
    with pytest.raises(ValueError, match="private"):
        await rest.create_answer(1, ONE_TIME, kind, data, private=True)
    with pytest.raises(ValueError, match="private"):
        await rest.create_answer(1, ONE_TIME, 7, "secret", private=True)
    with pytest.raises(ValueError, match="private"):
        await rest.create_answer(1, ONE_TIME, 6, private=True)

    assert discord.calls == []


@pytest.mark.parametrize("kind", [4, 7])
@pytest.mark.parametrize(
    "data", [None, {"content": "@everyone"}, models.TextDisplay(content="x")]
)
async def test_an_answer_with_a_message_always_has_safe_mentions(
    discord, rest, kind, data
) -> None:
    # Plain data could ping everyone, and nobody would notice.
    with pytest.raises(ValueError, match=r"layouts\.Message"):
        await rest.create_answer(1, ONE_TIME, kind, data)

    assert discord.calls == []


@pytest.mark.parametrize("kind", [5, 6, 8, 9])
async def test_a_message_goes_only_where_discord_shows_it(
    discord, rest, kind
) -> None:
    with pytest.raises(ValueError, match="message"):
        await rest.create_answer(1, ONE_TIME, kind, "Nobody would see this")

    assert discord.calls == []


async def test_an_expired_interaction_does_not_stop_the_client(
    discord, rest
) -> None:
    with pytest.raises(errors.UnauthorizedError, match="Invalid Webhook") as e:
        await rest.edit_answer(APP, models.Secret("expired"), "Late")
    assert "15 minutes" in str(e.value)

    await rest.send_message(5, "Still here")
    assert len(discord.channels[5]) == 1


# Limits.


async def test_the_limits_of_a_route_come_from_the_headers(
    discord, rest
) -> None:
    # Nobody told the client about these numbers. The server refuses
    # every call that comes too early.
    discord.limit(
        "POST", "/channels/{id}/messages", size=3, seconds=0.4, name="abc"
    )
    started = time.monotonic()

    async with asyncio.TaskGroup() as group:
        for number in range(8):
            group.create_task(rest.send_message(5, str(number)))

    assert discord.too_many == 0
    assert len(discord.channels[5]) == 8
    assert 0.8 <= time.monotonic() - started < 3


async def test_another_channel_does_not_wait(discord, rest) -> None:
    discord.limit(
        "POST", "/channels/{id}/messages", size=1, seconds=30, name="abc"
    )
    await rest.send_message(5, "x")

    async with asyncio.timeout(2):
        await rest.send_message(6, "x")
    assert discord.too_many == 0


async def test_two_routes_with_one_limit_count_together(discord, rest) -> None:
    messages = "/channels/{id}/messages"
    discord.limit("POST", messages, size=3, seconds=0.4, name="abc")
    discord.limit("GET", messages, size=3, seconds=0.4, name="abc")
    await rest.send_message(5, "x")
    await rest.request("GET", "/channels/5/messages")

    async with asyncio.TaskGroup() as group:
        for number in range(4):
            group.create_task(rest.send_message(5, str(number)))
            group.create_task(rest.request("GET", "/channels/5/messages"))

    assert discord.too_many == 0
    assert len(discord.calls) == 10


async def test_request_knows_the_limit_of_a_webhook(discord, rest) -> None:
    path = f"/webhooks/{{id}}/{fake_rest.WEBHOOK_TOKEN}"
    discord.limit("POST", path, size=2, seconds=0.4, name="hook")

    async with asyncio.TaskGroup() as group:
        for number in range(6):
            group.create_task(
                rest.request(
                    "POST",
                    f"/webhooks/77/{fake_rest.WEBHOOK_TOKEN}",
                    json={"content": str(number)},
                )
            )

    assert discord.too_many == 0
    assert len(discord.calls) == 6


async def test_a_caller_that_gives_up_uses_up_no_place(
    discord, rest, caplog
) -> None:
    path = "/channels/{id}/messages/{id}"
    discord.limit("PATCH", path, size=2, seconds=8, name="slow")
    message = await rest.send(5, "x")
    await rest.edit_message(5, message.id, "1")
    discord.slow_next(0.3, "global")
    other = asyncio.create_task(rest.send(6, "x"))
    await until(lambda: "too many calls" in caplog.text)

    # The route has a place, but the bot has to wait as a whole.
    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.1):
            await rest.edit_message(5, message.id, "2")
    async with asyncio.timeout(4):
        await other
        await rest.edit_message(5, message.id, "3")

    assert discord.channels[5][0]["content"] == "3"
    assert discord.too_many == 0


async def test_a_call_that_reached_nobody_uses_up_no_place(
    discord, rest, quick
) -> None:
    path = "/channels/{id}/messages/{id}"
    discord.limit("PATCH", path, size=3, seconds=30, name="slow")
    message = await rest.send(5, "x")
    await rest.edit_message(5, message.id, "1")

    # Windows needs two seconds to see that nobody listens.
    async with asyncio.timeout(20):
        await discord.go_away()
        with pytest.raises(errors.UnreachableError):
            await rest.edit_message(5, message.id, "2")
        await discord.come_back()
        await rest.edit_message(5, message.id, "3")

    assert discord.channels[5][0]["content"] == "3"
    assert discord.too_many == 0


async def test_a_call_whose_answer_was_lost_uses_up_a_place(
    discord, rest, quick
) -> None:
    path = "/channels/{id}/messages/{id}"
    discord.limit("PATCH", path, size=2, seconds=0.5, name="slow")
    message = await rest.send(5, "x")
    await rest.edit_message(5, message.id, "1")
    discord.drop_next(after=True)

    await rest.edit_message(5, message.id, "2")

    assert discord.too_many == 0
    assert len(discord.calls) == 4


async def test_after_a_429_the_client_waits_and_tries_again(
    discord, rest
) -> None:
    discord.slow_next(0.4)
    discord.slow_next(0.2)

    message = await rest.send_message(5, "Hello!")

    first, second, third = (call.at for call in discord.calls)
    assert message.content == "Hello!"
    assert second - first >= 0.4
    assert third - second >= 0.2
    assert len(discord.channels[5]) == 1


async def test_a_429_without_a_body_uses_the_header(discord, rest) -> None:
    discord.slow_next(0.3, body=False)

    await rest.send_message(5, "Hello!")

    first, second = (call.at for call in discord.calls)
    assert second - first >= 0.3


async def test_a_429_that_names_no_time_raises(discord, rest) -> None:
    discord.refuse_next(429, message="Slow down")

    with pytest.raises(errors.HTTPError) as caught:
        await rest.send_message(5, "Hello!")
    assert caught.value.status == 429


async def test_a_429_for_the_bot_stops_every_route_but_no_answer(
    discord, rest, caplog
) -> None:
    discord.slow_next(0.8, "global")
    first = asyncio.create_task(rest.send_message(5, "x"))
    await until(lambda: "too many calls" in caplog.text)

    async with asyncio.timeout(0.6):
        await rest.create_answer(1, ONE_TIME, 5)
    await rest.send_message(6, "x")
    await first

    refused, _, *others = (call.at for call in discord.calls)
    assert min(others) - refused >= 0.8


async def test_a_block_of_the_whole_address_stops_answers_too(
    discord, rest, caplog
) -> None:
    # Without Discord's JSON, the guard in front of Discord refused.
    discord.slow_next(0.4, body=False)
    first = asyncio.create_task(rest.send_message(5, "x"))
    await until(lambda: "too many calls" in caplog.text)

    await rest.create_answer(1, ONE_TIME, 5)
    await first

    refused, *others = (call.at for call in discord.calls)
    assert len(others) == 2
    assert min(others) - refused >= 0.4


async def test_all_routes_together_stay_below_fifty_a_second(
    discord, rest
) -> None:
    # The second group comes when the first is not a second old.
    async with asyncio.TaskGroup() as group:
        for channel in range(1, 51):
            group.create_task(rest.send_message(channel, "x"))
        await asyncio.sleep(0.6)
        for channel in range(51, 121):
            group.create_task(rest.send_message(channel, "x"))

    assert discord.too_many == 0
    times = sorted(call.at for call in discord.calls)
    assert len(times) == 120
    for early, late in zip(times, times[50:], strict=False):
        assert late - early >= 1


async def test_interaction_answers_do_not_wait_for_the_fifty(
    discord, rest
) -> None:
    async with asyncio.TaskGroup() as group:
        others = [
            group.create_task(rest.send_message(channel, "x"))
            for channel in range(1, 101)
        ]
        await until(lambda: len(discord.calls) == 50)
        for number in range(60):
            token = models.Secret(f"t{number}")
            await rest.create_answer(number, token, 5)
            await rest.edit_answer(APP, token, "Done")
            await rest.send_follow_up(APP, token, "More")
        assert not all(task.done() for task in others)

    assert discord.too_many == 0
    assert len(discord.calls) == 100 + 3 * 60


async def test_a_429_for_one_interaction_holds_up_no_other(
    discord, rest
) -> None:
    discord.slow_next(0.5)
    slow = asyncio.create_task(rest.create_answer(1, ONE_TIME, 5))
    await until(lambda: discord.calls)

    async with asyncio.timeout(0.4):
        await rest.create_answer(2, models.Secret("two"), 5)
    await slow
    assert set(discord.answers) == {"one-time", "two"}
    refused, _, repeated = (call.at for call in discord.calls)
    assert repeated - refused >= 0.5


# Trouble.


async def test_after_a_401_the_client_stops_and_raises(discord) -> None:
    client = restful.RESTClient("wrong-token", url=discord.url)
    async with asyncio.timeout(10), client:
        with pytest.raises(errors.UnauthorizedError) as caught:
            await client.send_message(5, "x")
        for _ in range(2):
            with pytest.raises(errors.UnauthorizedError):
                await client.request("GET", "/users/@me")

    assert caught.value.status == 401
    assert "DISCORD_TOKEN" in str(caught.value)
    assert "wrong-token" not in str(caught.value)
    assert ": 401. Unauthorized. " in str(caught.value)  # Not twice.
    assert caught.value.text == "401: Unauthorized"
    assert len(discord.calls) == 1


async def test_a_401_also_stops_the_calls_that_wait(discord) -> None:
    client = restful.RESTClient("wrong-token", url=discord.url)
    async with asyncio.timeout(10), client:
        results = await asyncio.gather(
            *(client.send_message(5, "x") for _ in range(20)),
            return_exceptions=True,
        )

    assert len(discord.calls) == 1
    kinds = {type(result) for result in results}
    assert kinds == {errors.UnauthorizedError}


@pytest.mark.parametrize(
    ("code", "kind", "advice"),
    [
        (50025, errors.UnauthorizedError, "or ask them to log in again"),
        (50026, errors.MissingScopeError, "Ask for the scope"),
    ],
)
async def test_a_problem_of_a_person_is_not_about_the_bot(
    discord: fake_rest.FakeREST,
    rest: restful.RESTClient,
    code: int,
    kind: type[errors.HTTPError],
    advice: str,
) -> None:
    for status in (401, 403):
        discord.refuse_next(status, code, "The person")
        with pytest.raises(kind, match=advice) as caught:
            await rest.add_guild_member(
                1, 6, access_token=models.Secret("old")
            )
        assert caught.value.status == status
        assert "DISCORD_TOKEN" not in str(caught.value)

    await rest.send_message(5, "The bot goes on")


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (400, errors.HTTPError),
        (403, errors.ForbiddenError),
        (404, errors.NotFoundError),
    ],
)
async def test_an_error_has_the_status_code_and_text(
    discord, rest, status, kind
) -> None:
    discord.refuse_next(status, 50013, "Missing Permissions")

    with pytest.raises(kind) as caught:
        await rest.send_message(5, "x")

    error = caught.value
    assert isinstance(error, errors.PhobosError)
    assert (error.status, error.code) == (status, 50013)
    assert error.text == "Missing Permissions"
    assert f"POST /channels/5/messages: {status}" in str(error)
    assert "Missing Permissions" in str(error)
    assert len(discord.calls) == 1


@pytest.mark.parametrize(
    ("status", "code", "advice"),
    [
        (403, 50001, "needs the permission VIEW_CHANNEL"),
        (403, 50005, "only its own messages"),
        (403, 50007, "No permission of the bot changes that"),
        (403, 50278, "share no server with it"),
        (403, 50013, "must also stand above them"),
        (400, 50034, "one by one"),
        (403, 40001, "Give the bot the permission that this needs."),
        (404, 10003, ""),
        (400, 50035, ""),
    ],
)
async def test_an_error_says_what_helps(
    status, code, advice, discord, rest
) -> None:
    discord.refuse_next(status, code, "No")

    with pytest.raises(errors.HTTPError) as caught:
        await rest.send_message(5, "x")

    assert advice in caught.value.advice
    assert bool(caught.value.advice) == bool(advice)
    assert str(caught.value).endswith(f"No. {caught.value.advice}".strip())
    # Nobody should look for a switch that is not there.
    if code in {50005, 50007, 50278}:
        assert "Give the bot" not in str(caught.value)


async def test_trouble_at_discord_gets_no_advice_about_the_bot(
    discord, rest, monkeypatch
) -> None:
    monkeypatch.setattr("phobos.restful.transport.PAUSES", ())
    discord.refuse_next(500, 50001, "No")

    with pytest.raises(errors.ServerError) as caught:
        await rest.send_message(5, "x")

    assert caught.value.advice == errors.ServerError.advice


async def test_a_null_in_an_error_hides_nothing_else(discord, rest) -> None:
    refused = fake_rest.RefusedError(400, 0, "")
    refused.body = {"message": "Unknown Message", "code": None, "global": None}
    discord.accidents.append(fake_rest.Accident(refused=refused))

    with pytest.raises(errors.HTTPError, match="Unknown Message") as caught:
        await rest.send_message(5, "x")
    assert caught.value.code == 0


async def test_an_error_names_the_wrong_fields(discord, rest) -> None:
    discord.refuse_next(
        400,
        50035,
        "Invalid Form Body",
        errors={
            "_errors": [{"code": "A", "message": "Too large."}],
            "embeds": {
                "0": {"url": {"_errors": [{"code": "B", "message": "Bad."}]}}
            },
        },
    )

    with pytest.raises(errors.HTTPError) as caught:
        await rest.send_message(5, "x")

    text = "Invalid Form Body: Too large. embeds.0.url: Bad."
    assert caught.value.text == text


async def test_after_a_5xx_the_client_tries_again(
    discord, rest, quick, caplog
) -> None:
    discord.fail_next(502)
    discord.fail_next(500, after=True)

    message = await rest.send_message(5, "x")

    # The second try was stored, although its answer was an error. The
    # third had the same number, so Discord did not post it twice.
    assert len(discord.calls) == 3
    assert len(discord.channels[5]) == 1
    assert str(message.id) == discord.channels[5][0]["id"]
    assert caplog.messages[0] == (
        "POST /channels/5/messages: 502. Discord gave no reason. This is "
        "Discord's fault, so it may work again later. Trying again in 0.0 s."
    )


async def test_after_a_lost_connection_the_client_tries_again(
    discord, rest, quick
) -> None:
    discord.drop_next()
    discord.drop_next(after=True)

    await rest.send_message(5, "x")

    assert len(discord.calls) == 3
    assert len(discord.channels[5]) == 1


@pytest.mark.parametrize("how", ["drop_next", "fail_next"])
async def test_a_first_answer_that_arrived_twice_is_fine(
    discord, rest, quick, how
) -> None:
    getattr(discord, how)(after=True)

    await rest.create_answer(1, ONE_TIME, 4, "Here")

    assert len(discord.calls) == 2
    assert discord.answers["one-time"]["data"]["content"] == "Here"
    with pytest.raises(errors.HTTPError) as caught:
        await rest.create_answer(1, ONE_TIME, 4, "Again")
    assert caught.value.code == 40060


async def test_an_answer_by_somebody_else_is_not_taken_for_ours(
    discord, rest, caplog
) -> None:
    await rest.create_answer(1, ONE_TIME, 4, "Theirs")
    await discord.go_away()
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        ours = asyncio.create_task(client.create_answer(1, ONE_TIME, 4, "Us"))
        await until(lambda: "Trying again" in caplog.text)
        await discord.come_back()

        # The first try reached nobody, so it cannot have done this.
        with pytest.raises(errors.HTTPError, match="already"):
            await ours


async def test_a_message_that_is_deleted_twice_is_fine(
    discord, rest, quick
) -> None:
    message = await rest.send(5, "x")
    discord.drop_next(after=True)

    await rest.delete_message(5, message.id)

    assert discord.channels[5] == []
    with pytest.raises(errors.NotFoundError):
        await rest.delete_message(5, message.id)


async def test_only_calls_of_the_bot_carry_its_token(discord, rest) -> None:
    await rest.create_answer(1, ONE_TIME, 4, "x")
    await rest.edit_answer(APP, ONE_TIME, "y")
    await rest.send_follow_up(APP, ONE_TIME, "z")
    await rest.send(5, "x")

    allowed = ["Authorization" in call.headers for call in discord.calls]
    assert allowed == [False, False, False, True]


async def test_two_equal_messages_are_two_messages(discord, rest) -> None:
    await rest.send_message(5, "x")
    await rest.send_message(5, "x")

    assert len(discord.channels[5]) == 2


async def test_a_file_is_complete_when_it_is_sent_again(
    discord, rest, quick
) -> None:
    discord.fail_next()
    file = layouts.File(name="a.txt", data=b"12345")

    message = await rest.send(5, layouts.Message(files=[file]))

    assert message.attachments[0].size == 5


async def test_the_client_gives_up_after_four_tries(
    discord, rest, quick
) -> None:
    for _ in range(4):
        discord.fail_next(503)
    with pytest.raises(errors.ServerError) as caught:
        await rest.send_message(5, "x")
    assert caught.value.status == 503
    assert "html" not in str(caught.value)
    assert len(discord.calls) == 4

    for _ in range(4):
        discord.drop_next()
    with pytest.raises(errors.UnreachableError, match="POST /channels/5"):
        await rest.send_message(5, "x")
    assert len(discord.calls) == 8


@pytest.mark.parametrize("method", ["POST", "post"])
async def test_what_could_happen_twice_is_not_tried_again(
    discord, rest, quick, method
) -> None:
    discord.fail_next(after=True)
    with pytest.raises(errors.ServerError):
        await rest.request(
            method, "/channels/5/messages", json={"content": "Hi"}
        )

    await rest.create_answer(1, ONE_TIME, 5)
    discord.drop_next(after=True)
    with pytest.raises(errors.UnreachableError):
        await rest.send_follow_up(APP, ONE_TIME, "More")
    assert len(discord.calls) == 3


async def test_the_pauses_grow() -> None:
    pauses = transport.PAUSES

    assert all(two >= 2 * one for one, two in itertools.pairwise(pauses))


async def test_no_try_happens_in_secret(discord, rest, monkeypatch) -> None:
    # aiohttp repeats some calls by itself when a connection dies. The
    # limits would not know about those.
    monkeypatch.setattr(transport, "PAUSES", ())
    await rest.request("GET", "/users/@me")
    discord.drop_next()

    with pytest.raises(errors.UnreachableError):
        await rest.request("GET", "/users/@me")

    assert len(discord.calls) == 2


async def test_a_call_that_never_left_is_always_tried_again(
    caplog, quick
) -> None:
    async with fake_rest.FakeREST() as gone:
        pass
    client = restful.RESTClient(fake_rest.TOKEN, url=gone.url)
    async with asyncio.timeout(10), client:
        with pytest.raises(errors.UnreachableError):
            await client.request("POST", "/channels/5/messages", json={})

    assert caplog.text.count("Trying again") == len(transport.PAUSES)


async def test_a_redirect_is_not_followed(discord, rest) -> None:
    # The token and the message must not travel to another server.
    discord.accidents.append(
        fake_rest.Accident(
            refused=fake_rest.RefusedError(
                302, 0, "", headers={"Location": f"{discord.url}/users/@me"}
            )
        )
    )

    with pytest.raises(errors.HTTPError):
        await rest.request("GET", "/guilds/1")
    assert len(discord.calls) == 1


async def test_the_client_works_only_inside_its_block(discord) -> None:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)

    with pytest.raises(errors.NotConnectedError, match="async with"):
        await client.send_message(5, "x")
    async with client:
        await client.send_message(5, "x")
    with pytest.raises(errors.NotConnectedError):
        await client.send_message(5, "x")


async def test_an_open_client_cannot_be_opened_again(discord, rest) -> None:
    with pytest.raises(errors.AlreadyUsedError, match="open already"):
        async with rest:
            pytest.fail("It would lose the connections of the outer block.")

    await rest.send_message(5, "The outer block still works")


async def test_a_client_from_another_event_loop_says_so(
    discord: fake_rest.FakeREST, rest: restful.RESTClient
) -> None:
    async def report() -> None:
        await rest.send_message(5, "x")

    with pytest.raises(errors.NotConnectedError, match="another event loop"):
        await asyncio.to_thread(asyncio.run, report())

    assert discord.calls == []


async def test_a_closed_client_can_be_opened_again(discord) -> None:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    for _ in range(2):
        async with client:
            await client.send_message(5, "x")

    assert len(discord.channels[5]) == 2


@pytest.mark.parametrize("kind", ["bot", "webhook"])
async def test_a_client_waits_for_its_limits_in_every_event_loop(
    discord, kind
) -> None:
    # A script without a loop of its own calls `asyncio.run` for each
    # job, and has one client for all of them.
    bot = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    webhook = restful.WebhookClient(discord.webhook_url)
    client, send, path = {
        "bot": (
            bot,
            lambda: bot.send_message(5, "x"),
            "/channels/{id}/messages",
        ),
        "webhook": (
            webhook,
            lambda: webhook.send("x"),
            f"/webhooks/{{id}}/{fake_rest.WEBHOOK_TOKEN}",
        ),
    }[kind]
    discord.limit("POST", path, size=2, seconds=0.3, name="few")

    async def report() -> None:
        async with client:
            for _ in range(4):
                await send()

    for _ in range(3):
        await asyncio.to_thread(asyncio.run, report())

    assert len(discord.calls) == 12
    # Each job also remembers what the one before it has used up.
    assert discord.too_many == 0


@pytest.mark.parametrize("token", ["", "abc\n", "a b"])
def test_a_token_that_cannot_work_raises_at_once(token) -> None:
    with pytest.raises(ValueError, match="DISCORD_TOKEN") as caught:
        restful.RESTClient(token)
    if token:
        assert token not in str(caught.value)


async def test_the_token_is_never_shown(discord, caplog, quick) -> None:
    caplog.set_level(logging.DEBUG)
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        discord.fail_next()
        await client.send_message(5, "x")
        discord.slow_next(0.01)
        await client.create_answer(1, ONE_TIME, 5)
        discord.drop_next()
        with pytest.raises(errors.UnreachableError) as caught:
            await client.send_follow_up(APP, ONE_TIME, "x")

    phobos = [
        one.getMessage()
        for one in caplog.records
        if one.name.startswith("phobos")
    ]
    assert phobos
    shown = f"{phobos} {client!r} {vars(client)!r} {caught.value!r}"
    assert fake_rest.TOKEN not in shown
    assert "one-time" not in shown


@pytest.mark.parametrize(
    "call",
    [
        lambda rest: rest.create_answer(1, ONE_TIME, 5),
        lambda rest: rest.edit_answer(APP, ONE_TIME, "x"),
        lambda rest: rest.edit_answer(APP, ONE_TIME, "x", message_id=3),
        lambda rest: rest.delete_answer(APP, ONE_TIME),
        lambda rest: rest.send_follow_up(APP, ONE_TIME, "x"),
    ],
    ids=["create", "edit", "edit-later", "delete", "follow-up"],
)
async def test_a_refused_answer_leaves_no_token_in_a_variable(
    discord, rest, call
) -> None:
    # Some log tools print the variables of each function that failed.
    discord.refuse_next(400, 50035, "Invalid Form Body")

    with pytest.raises(errors.HTTPError) as caught:
        await call(rest)

    shown = variables.show(caught.value)
    assert "/***" in shown
    assert ONE_TIME.reveal() in discord.calls[0].path
    assert ONE_TIME.reveal() not in shown


async def test_a_broken_reason_leaves_no_token_in_a_variable(rest) -> None:
    # Half of an emoji. A text that somebody cuts can end like this.
    with pytest.raises(UnicodeEncodeError) as caught:
        await rest.create_guild_ban(1, 6, reason="\ud83d")

    shown = variables.show(caught.value)
    assert "/bans/6" in shown
    assert fake_rest.TOKEN not in shown
