"""A webhook needs only its URL, and never shows it."""

import asyncio
import logging
import traceback

import pytest

from fake_discord import rest as fake_rest
from models import variables
from phobos import errors
from phobos import layouts
from phobos import models
from phobos import restful
from phobos.restful import base
from phobos.restful import transport


@pytest.fixture
async def discord():
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def hook(discord):
    client = restful.WebhookClient(discord.webhook_url, name="Builds")
    async with client:
        yield client


async def test_a_url_is_enough(discord, hook) -> None:
    message = await hook.send("Build 42 passed")

    assert isinstance(message, models.Message)
    assert message.content == "Build 42 passed"
    assert message.author.username == "Builds"
    call = discord.calls[0]
    assert "Authorization" not in call.headers
    assert call.headers["User-Agent"].startswith("DiscordBot (")
    # Discord copies the URL without a version. That means version 6.
    assert call.raw_path.startswith("/api/v10/webhooks/77/")
    # Otherwise nobody learns that a message was not saved.
    assert call.query["wait"] == "true"


async def test_a_webhook_from_a_login_has_a_hidden_url(
    discord: fake_rest.FakeREST,
) -> None:
    # `models.AccessToken.webhook` has one, and nobody has to reveal it.
    url = models.Secret(discord.webhook_url)
    webhook = models.Webhook(id=models.Snowflake(77), url=url)
    assert webhook.url is not None

    async with restful.WebhookClient(webhook.url) as hook:
        message = await hook.send("Hello!")

    assert message.content == "Hello!"
    assert discord.calls[0].path == f"/webhooks/77/{fake_rest.WEBHOOK_TOKEN}"
    assert fake_rest.WEBHOOK_TOKEN not in f"{webhook} {vars(hook)}"


async def test_the_name_may_stay_as_it_is(discord) -> None:
    async with restful.WebhookClient(discord.webhook_url) as hook:
        message = await hook.send("x")

    assert message.author.username == "Hook"
    assert "username" not in discord.calls[0].json


async def test_each_message_can_have_a_name_and_a_picture(
    discord, hook
) -> None:
    ada = await hook.send("Hi", name="Ada", avatar_url="https://x.y/a.png")
    usual = await hook.send("Hi")

    assert (ada.author.username, usual.author.username) == ("Ada", "Builds")
    first, second = (call.json for call in discord.calls)
    assert first["username"] == "Ada"
    assert first["avatar_url"] == "https://x.y/a.png"
    assert second["username"] == "Builds"
    assert "avatar_url" not in second


async def test_a_whole_webhook_is_enough(discord, monkeypatch) -> None:
    monkeypatch.setattr(base, "URL", discord.url)
    # `create_webhook` returns the token, and a login the URL.
    for given in (
        {"token": models.Secret(fake_rest.WEBHOOK_TOKEN)},
        {"url": models.Secret(discord.webhook_url)},
    ):
        webhook = models.Webhook(id=models.Snowflake(77), **given)
        async with restful.WebhookClient(webhook, name="Bridge") as hook:
            message = await hook.send("Hello!")

        assert message.author.username == "Bridge"
        path = f"/webhooks/77/{fake_rest.WEBHOOK_TOKEN}"
        assert discord.calls[-1].path == path
        assert fake_rest.WEBHOOK_TOKEN not in f"{webhook} {vars(hook)}"


def test_a_webhook_without_its_token_says_why() -> None:
    for kind in models.WebhookType:
        webhook = models.Webhook(id=models.Snowflake(7), type=kind)
        with pytest.raises(ValueError, match="without its token") as caught:
            restful.WebhookClient(webhook)
        assert "MANAGE_WEBHOOKS" in str(caught.value)


def test_a_strange_webhook_does_not_show_its_token() -> None:
    webhook = models.Webhook(
        id=models.Snowflake(7), token=models.Secret("secret/github")
    )

    with pytest.raises(ValueError, match="webhook URL") as caught:
        restful.WebhookClient(webhook)
    assert "secret" not in str(caught.value)
    assert "secret/github" not in variables.show(caught.value)


async def test_embeds_files_and_layouts_work_too(discord, hook) -> None:
    report = await hook.send(
        layouts.Message(
            embeds=[layouts.Embed(title="Sales")],
            files=[layouts.File(name="a.txt", data=b"1")],
        )
    )
    layout = await hook.send(layouts.layout(layouts.text("## News")))

    assert report.attachments[0].filename == "a.txt"
    # Without `with_components`, Discord drops the parts in silence.
    assert layout.components == (models.TextDisplay(content="## News"),)


async def test_a_thread_in_the_url_is_kept(discord) -> None:
    url = f"{discord.webhook_url}?thread_id=33"
    async with restful.WebhookClient(url) as hook:
        message = await hook.send("x")

    assert message.channel_id == 33


async def test_the_limit_comes_from_the_headers(discord, hook) -> None:
    path = f"/webhooks/{{id}}/{fake_rest.WEBHOOK_TOKEN}"
    discord.limit("POST", path, size=2, seconds=0.4, name="hook")

    await asyncio.gather(*(hook.send(str(number)) for number in range(5)))

    assert discord.too_many == 0
    assert len(discord.calls) == 5


@pytest.mark.parametrize(
    ("status", "kind"),
    [(401, errors.UnauthorizedError), (404, errors.NotFoundError)],
)
async def test_a_webhook_that_is_gone_is_not_used_again(
    discord, hook, status, kind
) -> None:
    discord.refuse_next(status, 10015, "Unknown Webhook")

    for _ in range(3):
        with pytest.raises(kind, match="Unknown Webhook"):
            await hook.send("x")
    assert len(discord.calls) == 1


async def test_a_client_that_stopped_names_each_call(
    discord: fake_rest.FakeREST, hook: restful.WebhookClient
) -> None:
    discord.refuse_next(404, 10015, "Unknown Webhook")

    with pytest.raises(errors.NotFoundError) as first:
        await hook.send("x")
    with pytest.raises(errors.NotFoundError) as second:
        await hook.delete_webhook()

    # Everything else is what Discord said to the first call.
    assert str(first.value).startswith("POST /webhooks/77/")
    assert str(second.value) == str(first.value).replace("POST", "DELETE")
    assert (second.value.status, second.value.code) == (404, 10015)
    assert len(discord.calls) == 1


async def test_a_message_is_never_posted_twice(
    discord, hook, monkeypatch
) -> None:
    monkeypatch.setattr(transport, "PAUSES", (0.01,))
    # Webhooks have no way to recognise a repeated message.
    discord.drop_next(after=True)

    with pytest.raises(errors.UnreachableError):
        await hook.send("x")
    assert len(discord.calls) == 1


async def test_the_url_is_never_shown(
    discord, hook, caplog, monkeypatch
) -> None:
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(transport, "PAUSES", (0.01,))
    secret = fake_rest.WEBHOOK_TOKEN
    shown = [repr(hook), repr(vars(hook))]

    discord.slow_next(0.01)
    await hook.send("x")
    # The HTTP library puts the whole URL into the error for this one.
    discord.garble_next()
    with pytest.raises(errors.UnreachableError) as garbled:
        await hook.send("x")
    discord.refuse_next(404, 10015, "Unknown Webhook")
    with pytest.raises(errors.NotFoundError) as gone:
        await hook.send("x")
    for caught in (garbled, gone):
        shown += traceback.format_exception(caught.value)
        assert caught.value.__context__ is None

    shown += [record.getMessage() for record in caplog.records]
    assert not [text for text in shown if secret in text]


@pytest.mark.parametrize(
    "url",
    [
        "",
        "https://discord.com/channels/1/secret",
        "https://discord.com/api/webhooks/1",
        "https://discord.com/api/webhooks/1/secret/github",
        "ftp://discord.com/api/webhooks/1/secret",
        "https://discord.com/api/webhooks/1/secret\nx",
    ],
)
def test_a_wrong_url_raises_and_is_not_shown(url) -> None:
    for form in (url, models.Secret(url)):
        with pytest.raises(ValueError, match="webhook URL") as caught:
            restful.WebhookClient(form)
        assert "secret" not in str(caught.value)
        assert "secret" not in variables.show(caught.value)


def test_a_url_as_bytes_says_what_to_write() -> None:
    url = b"https://discord.com/api/webhooks/1/secret"

    with pytest.raises(ValueError) as caught:
        restful.WebhookClient(url)

    assert str(caught.value) == (
        "The URL of a webhook must be a text, but this is bytes. Write "
        "url.decode()."
    )
    assert "secret" not in variables.show(caught.value)


async def test_a_refused_call_leaves_no_secret_in_a_variable(
    discord, hook
) -> None:
    # Some log tools print the variables of each function that failed.
    for call in (
        lambda: hook.send("x"),
        lambda: hook.get_message(1),
        lambda: hook.edit_message(1, "x"),
        lambda: hook.delete_message(1),
        hook.get_webhook,
        lambda: hook.modify_webhook(name="x"),
        hook.delete_webhook,
    ):
        discord.refuse_next(400, 50035, "Invalid Form Body")
        with pytest.raises(errors.HTTPError) as caught:
            await call()
        shown = variables.show(caught.value)
        assert "/***" in shown
        assert fake_rest.WEBHOOK_TOKEN not in shown


async def test_an_unreadable_answer_leaves_no_secret_in_a_variable(
    discord, hook
) -> None:
    broken = {"id": "7", "token": fake_rest.WEBHOOK_TOKEN, "channel_id": []}
    for call in (hook.get_webhook, lambda: hook.modify_webhook(name="x")):
        discord.reply_next(broken)
        with pytest.raises(errors.DecodeError) as caught:
            await call()
        shown = variables.show(caught.value)
        assert "Webhook" in shown
        assert fake_rest.WEBHOOK_TOKEN not in shown


@pytest.mark.parametrize(
    "url",
    [
        "https://discord.com/api/webhooks/1/a-B_9",
        "https://canary.discord.com/api/v9/webhooks/1/a-B_9",
        "https://discordapp.com/api/webhooks/1/a-B_9?thread_id=5",
    ],
)
def test_urls_that_discord_hands_out_are_fine(url) -> None:
    restful.WebhookClient(url)


async def test_the_client_works_only_inside_its_block(discord) -> None:
    hook = restful.WebhookClient(discord.webhook_url)

    with pytest.raises(errors.NotConnectedError, match="async with"):
        await hook.send("x")
