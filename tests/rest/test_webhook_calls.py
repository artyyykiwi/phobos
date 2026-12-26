"""With only its URL, a webhook can do all that Discord allows."""

import logging
import traceback

import pytest

from fake_discord import rest as fake_rest
from phobos import errors
from phobos import layouts
from phobos import models
from phobos import restful
from phobos.restful import transport

PICTURE = b"\x89PNG and more"


@pytest.fixture
async def discord():
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def hook(discord):
    async with restful.WebhookClient(discord.webhook_url) as client:
        yield client


# Its own messages.


async def test_its_messages_can_be_read_changed_and_deleted(
    discord, hook
) -> None:
    sent = await hook.send("Build 42 runs")

    before = await hook.get_message(sent.id)
    after = await hook.edit_message(sent.id, "Build 42 passed")
    await hook.delete_message(sent.id)

    assert before.content == "Build 42 runs"
    assert after.id == sent.id
    assert after.content == "Build 42 passed"
    assert discord.channels[0] == []
    path = f"/webhooks/77/{fake_rest.WEBHOOK_TOKEN}/messages/{sent.id}"
    assert [(call.method, call.path) for call in discord.calls[1:]] == [
        ("GET", path),
        ("PATCH", path),
        ("DELETE", path),
    ]
    assert not any("Authorization" in call.headers for call in discord.calls)


async def test_a_changed_message_looks_exactly_like_the_new_one(
    discord, hook
) -> None:
    sent = await hook.send(
        layouts.Message(
            content="@everyone",
            files=[layouts.File(name="old.txt", data=b"1")],
        )
    )

    report = await hook.edit_message(
        sent.id,
        layouts.Message(
            content="@everyone <@6>",
            embeds=[layouts.Embed(title="Sales")],
            files=[layouts.File(name="new.txt", data=b"2")],
        ),
    )
    layout = await hook.edit_message(
        sent.id, layouts.layout(layouts.text("## News"))
    )

    assert [file.filename for file in report.attachments] == ["new.txt"]
    # Without `with_components`, Discord drops the parts in silence.
    assert layout.components == (models.TextDisplay(content="## News"),)
    assert discord.pings == ["users:6"]


async def test_a_bad_change_raises_before_anything_is_sent(
    discord, hook
) -> None:
    with pytest.raises(errors.InvalidMessageError):
        await hook.edit_message(5, "x" * 2001)
    assert discord.calls == []


async def test_a_message_in_a_thread_needs_the_thread(discord, hook) -> None:
    sent = await hook.send("x", thread_id=33)
    assert sent.channel_id == 33

    with pytest.raises(errors.NotFoundError):
        await hook.get_message(sent.id)
    assert (await hook.get_message(sent.id, thread_id=33)).id == sent.id
    await hook.edit_message(sent.id, "y", thread_id=33)
    assert discord.channels[33][0]["content"] == "y"
    await hook.delete_message(sent.id, thread_id=33)
    assert discord.channels[33] == []


async def test_the_thread_of_the_url_is_the_usual_one(discord) -> None:
    url = f"{discord.webhook_url}?thread_id=33"
    async with restful.WebhookClient(url) as hook:
        usual = await hook.send("x")
        other = await hook.send("x", thread_id=44)
        post = await hook.send("x", thread_name="Plans")
        await hook.edit_message(usual.id, "y")
        await hook.edit_message(other.id, "y", thread_id=44)
        await hook.delete_message(usual.id)

    assert (usual.channel_id, other.channel_id) == (33, 44)
    assert post.channel_id not in {0, 33, 44}
    assert discord.channels[33] == []
    assert discord.channels[44][0]["content"] == "y"


async def test_a_forum_gets_a_post_with_labels(discord, hook) -> None:
    post = await hook.send("x", thread_name="Plans", applied_tags=[7, 8])
    more = await hook.send("y", thread_id=post.channel_id)

    assert more.channel_id == post.channel_id
    first, second = (call.json for call in discord.calls)
    assert first["thread_name"] == "Plans"
    assert first["applied_tags"] == ["7", "8"]
    assert not second.keys() & {"thread_name", "applied_tags", "tts"}


@pytest.mark.parametrize(
    ("options", "problem"),
    [
        ({"thread_id": 3, "thread_name": "Plans"}, "only one of them"),
        ({"thread_id": 3, "applied_tags": [7]}, "Only a new post"),
        ({"applied_tags": [7]}, "Only a new post"),
    ],
)
async def test_options_that_would_get_lost_raise(
    discord, hook, options, problem
) -> None:
    with pytest.raises(ValueError, match=problem):
        await hook.send("x", **options)
    assert discord.calls == []


async def test_a_webhook_can_be_read_out_loud(hook) -> None:
    assert (await hook.send("Dinner!", tts=True)).tts
    assert not (await hook.send("Dinner!")).tts


# The webhook itself.


async def test_the_webhook_can_be_read_and_changed(discord, hook) -> None:
    before = await hook.get_webhook()
    after = await hook.modify_webhook(name="Builds", avatar=PICTURE)
    same = await hook.modify_webhook()
    bare = await hook.modify_webhook(avatar=None)

    assert isinstance(before, models.Webhook)
    assert (before.id, before.name, before.channel_id) == (77, "Hook", 5)
    assert (after.name, after.avatar) == ("Builds", "a1b2")
    assert same == after
    assert (bare.name, bare.avatar) == ("Builds", None)
    path = f"/webhooks/77/{fake_rest.WEBHOOK_TOKEN}"
    assert {call.path for call in discord.calls} == {path}
    # The new name holds for the messages too.
    assert (await hook.send("x")).author.username == "Builds"


async def test_a_picture_that_is_none_raises(discord, hook) -> None:
    with pytest.raises(ValueError, match="This is not a PNG"):
        await hook.modify_webhook(avatar=b"text")
    assert discord.calls == []


async def test_a_deleted_webhook_is_not_used_again(discord, hook) -> None:
    await hook.delete_webhook()
    assert discord.webhook.is_gone

    for call in (
        hook.send("x"),
        hook.get_message(5),
        hook.get_webhook(),
        hook.delete_webhook(),
    ):
        with pytest.raises(errors.NotFoundError, match="deleted the webhook"):
            await call
    assert len(discord.calls) == 1


async def test_a_lost_answer_does_not_hide_that_it_worked(
    discord, hook, monkeypatch
) -> None:
    monkeypatch.setattr(transport, "PAUSES", (0.01,))
    sent = await hook.send("x")

    discord.drop_next(after=True)
    await hook.delete_message(sent.id)
    discord.drop_next(after=True)
    await hook.delete_webhook()

    assert discord.channels[0] == []
    assert discord.webhook.is_gone


# What ends the client, and what does not.


async def test_a_message_that_is_gone_ends_nothing_else(discord, hook) -> None:
    for call in (
        hook.get_message(5),
        hook.edit_message(5, "x"),
        hook.delete_message(5),
    ):
        with pytest.raises(errors.NotFoundError, match="Unknown Message"):
            await call

    assert (await hook.send("x")).content == "x"


@pytest.mark.parametrize("is_usual", [False, True])
async def test_a_thread_that_is_gone_ends_nothing_else(
    discord, is_usual
) -> None:
    place = "?thread_id=33" if is_usual else ""
    options = {} if is_usual else {"thread_id": 33}
    async with restful.WebhookClient(discord.webhook_url + place) as hook:
        discord.refuse_next(404, 10003, "Unknown Channel")
        with pytest.raises(errors.NotFoundError, match="Unknown Channel"):
            await hook.send("x", **options)

        assert (await hook.send("x", thread_id=44)).channel_id == 44
        assert (await hook.send("x", thread_name="new")).content == "x"
        assert (await hook.get_webhook()).id == 77
        await hook.delete_webhook()
    assert discord.webhook.is_gone


async def test_a_thread_that_is_gone_is_not_asked_for_again(
    discord, hook
) -> None:
    discord.refuse_next(404, 10003, "Unknown Channel")
    with pytest.raises(errors.NotFoundError):
        await hook.send("x", thread_id=33)

    # Discord blocks programs that keep trying.
    for call in (
        hook.send("x", thread_id=33),
        hook.get_message(5, thread_id=33),
        hook.edit_message(5, "x", thread_id=33),
        hook.delete_message(5, thread_id=33),
    ):
        with pytest.raises(errors.NotFoundError, match="thread is gone"):
            await call
    assert len(discord.calls) == 1


async def test_without_its_channel_the_client_stops(discord, hook) -> None:
    discord.refuse_next(404, 10003, "Unknown Channel")

    for _ in range(3):
        with pytest.raises(errors.NotFoundError, match="Unknown Channel"):
            await hook.send("x")
    assert len(discord.calls) == 1


async def test_a_404_that_is_not_about_the_webhook_ends_nothing(
    discord, hook
) -> None:
    # Something between here and Discord can send one, without a code.
    discord.refuse_next(404, 0, "Not Found")

    with pytest.raises(errors.NotFoundError):
        await hook.get_message(5)
    assert (await hook.send("x")).content == "x"


@pytest.mark.parametrize(
    "name", ["get_message", "edit_message", "delete_message", "get_webhook"]
)
async def test_every_call_notices_that_the_webhook_is_gone(
    discord, hook, name
) -> None:
    discord.webhook.is_gone = True
    data = {"get_webhook": (), "edit_message": (5, "x")}.get(name, (5,))

    for _ in range(3):
        with pytest.raises(errors.NotFoundError, match="Unknown Webhook"):
            await getattr(hook, name)(*data)
    assert len(discord.calls) == 1


async def test_a_wrong_token_stops_the_client(discord) -> None:
    url = discord.webhook_url + "-and-a-typo"
    async with restful.WebhookClient(url) as hook:
        for _ in range(3):
            with pytest.raises(errors.UnauthorizedError):
                await hook.get_message(5)
    assert len(discord.calls) == 1


async def test_no_call_shows_the_token(
    discord, hook, caplog, monkeypatch
) -> None:
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(transport, "PAUSES", (0.01,))
    shown = []

    for name, data in {
        "get_message": (5,),
        "edit_message": (5, "x"),
        "delete_message": (5,),
        "get_webhook": (),
        "modify_webhook": (),
        "delete_webhook": (),
    }.items():
        # The HTTP library puts the whole URL into the error for these.
        discord.garble_next()
        discord.garble_next()
        with pytest.raises(errors.UnreachableError) as garbled:
            await getattr(hook, name)(*data)
        discord.refuse_next(400, 0, "No")
        with pytest.raises(errors.HTTPError) as refused:
            await getattr(hook, name)(*data)
        for caught in (garbled, refused):
            shown += traceback.format_exception(caught.value)
    webhook = await hook.get_webhook()
    await hook.delete_webhook()
    with pytest.raises(errors.NotFoundError) as gone:
        await hook.send("x")
    shown += traceback.format_exception(gone.value)
    shown += [repr(webhook), str(webhook), repr(hook), repr(vars(hook))]
    shown += [record.getMessage() for record in caplog.records]

    assert len(shown) > 20
    assert not [text for text in shown if fake_rest.WEBHOOK_TOKEN in text]
