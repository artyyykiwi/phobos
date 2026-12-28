"""Every call that sends takes the same words, and none pings by itself."""

from collections.abc import AsyncIterator, Awaitable, Callable
import dataclasses
import json
from typing import Any

import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import chat
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import restful

SILENT = 1 << 12
HIDDEN = 1 << 2
NASTY = "@everyone @here <@&7> Free gifts!"

CARD = layouts.Embed("Curiosity")
FILE = layouts.File("map.png", b"1")
YES = models.Button(custom_id="yes", label="Yes")
NO = models.Button(custom_id="no", label="No")
POLL = layouts.Poll("Where?", ["Jezero", "Gale"])

type Send = Callable[..., Awaitable[object]]


@dataclasses.dataclass
class World:
    """A Discord with one person, and both clients."""

    discord: fake_discord.FakeREST
    rest: restful.RESTClient
    hook: restful.WebhookClient
    ada: fake_discord.FakePerson

    @property
    def old(self) -> int:
        """The ID of a message that the bot wrote before."""
        self.discord.fill(5, 1)
        return int(self.discord.channels[5][-1]["id"])

    @property
    def message(self) -> models.Message:
        """The same, as an object with methods."""
        self.discord.fill(5, 1)
        raw = json.dumps(self.discord.channels[5][-1]).encode()
        return models.connect(models.decode(raw, models.Message), self.rest)

    def connect[T](self, thing: T) -> T:
        return models.connect(thing, self.rest)

    def answer(self, *, kind: str = "command") -> interactions.Context:
        """Returns the context of a command, or of a button."""
        if kind == "chat":
            raw = json.dumps(self.ada.write("!roll")).encode()
            said = events.decode("MESSAGE_CREATE", raw)
            assert isinstance(said, events.MessageCreate)
            return chat.ChatContext(said, self.rest)
        if kind == "button":
            self.discord.fill(5, 1)
            used = self.ada.click("yes", self.discord.channels[5][-1])
        else:
            used = self.ada.use("roll")
        raw = json.dumps(used).encode()
        event = events.decode("INTERACTION_CREATE", raw)
        assert isinstance(event, events.InteractionCreate)
        return interactions.InteractionContext(event, self.rest)


@pytest.fixture
async def world() -> AsyncIterator[World]:
    async with fake_discord.FakeREST() as discord:
        discord.commands = [{"type": 1, "name": "roll", "description": "x"}]
        rest = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
        hook = restful.WebhookClient(discord.webhook_url)
        async with rest, hook:
            yield World(discord, rest, hook, fake_discord.FakePerson(discord))


CHANNEL = models.Channel(
    id=models.Snowflake(5), type=models.ChannelType.GUILD_TEXT
)
FORUM = models.Channel(
    id=models.Snowflake(5), type=models.ChannelType.GUILD_FORUM
)
ADA = models.User(id=models.Snowflake(6), username="ada")


# Each of these prepares one call, and returns what takes a message.


async def rest_send(world: World) -> Send:
    return lambda *all, **parts: world.rest.send(5, *all, **parts)


async def rest_send_message(world: World) -> Send:
    return lambda *all, **parts: world.rest.send_message(5, *all, **parts)


async def rest_start_forum_thread(world: World) -> Send:
    return lambda *all, **parts: world.rest.start_forum_thread(
        5, "Plans", *all, **parts
    )


async def rest_create_answer(world: World) -> Send:
    world.ada.use("roll")
    return lambda *all, **parts: world.rest.create_answer(
        1, models.Secret(world.ada.tokens[-1]), 4, *all, **parts
    )


async def rest_send_follow_up(world: World) -> Send:
    send = await rest_create_answer(world)
    await send("First")
    return lambda *all, **parts: world.rest.send_follow_up(
        9, models.Secret(world.ada.tokens[-1]), *all, **parts
    )


async def hook_send(world: World) -> Send:
    return world.hook.send


async def channel_send(world: World) -> Send:
    return world.connect(CHANNEL).send


async def channel_create_post(world: World) -> Send:
    return lambda *all, **parts: world.connect(FORUM).create_post(
        "Plans", *all, **parts
    )


async def message_respond(world: World) -> Send:
    return world.message.respond


async def message_reply(world: World) -> Send:
    return world.message.reply


async def user_send(world: World) -> Send:
    return world.connect(ADA).send


async def member_send(world: World) -> Send:
    return world.connect(models.Member(user=ADA)).send


async def command_respond(world: World) -> Send:
    return world.answer().respond


async def command_respond_again(world: World) -> Send:
    context = world.answer()
    await context.respond("First")
    return context.respond


async def chat_respond(world: World) -> Send:
    return world.answer(kind="chat").respond


NEW = [
    rest_send,
    rest_send_message,
    rest_start_forum_thread,
    rest_create_answer,
    rest_send_follow_up,
    hook_send,
    channel_send,
    channel_create_post,
    message_respond,
    message_reply,
    user_send,
    member_send,
    command_respond,
    command_respond_again,
    chat_respond,
]


async def rest_edit_message(world: World) -> Send:
    old = world.old
    return lambda *all, **parts: world.rest.edit_message(5, old, *all, **parts)


async def rest_update(world: World) -> Send:
    world.answer(kind="button")
    return lambda *all, **parts: world.rest.create_answer(
        1, models.Secret(world.ada.tokens[-1]), 7, *all, **parts
    )


async def rest_edit_answer(world: World) -> Send:
    send = await rest_create_answer(world)
    await send("First")
    return lambda *all, **parts: world.rest.edit_answer(
        9, models.Secret(world.ada.tokens[-1]), *all, **parts
    )


async def hook_edit_message(world: World) -> Send:
    sent = await world.hook.send("First")
    return lambda *all, **parts: world.hook.edit_message(
        sent.id, *all, **parts
    )


async def message_edit(world: World) -> Send:
    return world.message.edit


async def command_update(world: World) -> Send:
    context = world.answer()
    await context.respond("First")
    return context.update


async def chat_update(world: World) -> Send:
    context = world.answer(kind="chat")
    await context.respond("First")
    return context.update


async def button_update(world: World) -> Send:
    return world.answer(kind="button").update


EDITS = [
    rest_edit_message,
    rest_update,
    rest_edit_answer,
    hook_edit_message,
    message_edit,
    command_update,
    chat_update,
    button_update,
]


def read_last(world: World) -> dict[str, Any]:
    """Returns the message inside of the last call."""
    sent = world.discord.calls[-1].json
    return sent.get("data") or sent.get("message") or sent


def list_sent(world: World, first: int) -> list[object]:
    """Lists the calls from there on that carry a message."""
    return [
        call.json
        for call in world.discord.calls[first:]
        if "recipient_id" not in call.json
    ]


@pytest.mark.parametrize("prepare", [*NEW, *EDITS])
async def test_a_text_can_have_more_parts(world, prepare) -> None:
    send = await prepare(world)

    await send("Look", embeds=[CARD], files=[FILE], components=[YES, NO])

    sent = read_last(world)
    assert sent["content"] == "Look"
    assert sent["embeds"] == [{"title": "Curiosity"}]
    assert sent["attachments"] == [{"id": 0, "filename": "map.png"}]
    (row,) = sent["components"]
    assert [part["custom_id"] for part in row["components"]] == ["yes", "no"]
    assert world.discord.calls[-1].files["files[0]"].data == b"1"


@pytest.mark.parametrize("prepare", [*NEW, *EDITS])
async def test_an_embed_is_a_message_too(world, prepare) -> None:
    send = await prepare(world)

    await send(CARD, components=[YES])

    sent = read_last(world)
    assert sent["embeds"] == [{"title": "Curiosity"}]
    assert len(sent["components"]) == 1
    assert not sent.get("content")


# The first one is too close to Discord: its data can be no message.
WITHOUT_A_TEXT = [each for each in NEW if each is not rest_create_answer]


@pytest.mark.parametrize("prepare", WITHOUT_A_TEXT)
async def test_a_new_message_needs_no_text(world, prepare) -> None:
    send = await prepare(world)

    await send(embeds=[CARD], files=[FILE])

    sent = read_last(world)
    assert sent["embeds"] == [{"title": "Curiosity"}]
    assert not sent.get("content")

    before = len(world.discord.calls)
    with pytest.raises(errors.InvalidMessageError, match="it is empty"):
        await send()
    with pytest.raises(ValueError, match=r"'embed' here\. Did you mean"):
        await send(embed=CARD)
    assert list_sent(world, before) == []


@pytest.mark.parametrize(
    "prepare", [each for each in EDITS if each is not rest_update]
)
async def test_a_change_without_a_text_would_wipe_the_old_one(
    world, prepare
) -> None:
    send = await prepare(world)
    before = len(world.discord.calls)

    with pytest.raises(TypeError, match="message"):
        await send(components=[])

    assert len(world.discord.calls) == before


@pytest.mark.parametrize("prepare", [*NEW, *EDITS])
async def test_a_wrong_word_is_named_and_nothing_goes_out(
    world, prepare
) -> None:
    send = await prepare(world)
    before = len(world.discord.calls)

    with pytest.raises(ValueError, match="Did you mean embeds"):
        await send("Look", embed=CARD)
    with pytest.raises(errors.InvalidMessageError, match="only once"):
        await send(layouts.Message("x", previews=False), previews=False)
    with pytest.raises(errors.InvalidMessageError, match=r"embeds=\[\.\.\.\]"):
        await send("Look", embeds=CARD)

    assert list_sent(world, before) == []


WITH_STICKERS = {
    rest_send,
    rest_send_message,
    rest_start_forum_thread,
    channel_send,
    channel_create_post,
    message_respond,
    message_reply,
    user_send,
    member_send,
}


@pytest.mark.parametrize(
    "prepare", [one for one in (*NEW, *EDITS) if one not in WITH_STICKERS]
)
async def test_a_word_of_another_call_is_not_ignored(world, prepare) -> None:
    send = await prepare(world)
    before = len(world.discord.calls)

    for word, value in {"stickers": [5], "edits": None, "message": 1}.items():
        with pytest.raises((ValueError, TypeError), match=word):
            await send("Look", **{word: value})

    assert list_sent(world, before) == []


MANY_FORMS = [
    ((NASTY,), {}),
    ((layouts.Message(NASTY),), {}),
    ((layouts.layout(NASTY),), {}),
    ((layouts.layout(layouts.box(NASTY)),), {}),
    ((NASTY,), {"embeds": [layouts.Embed(NASTY, NASTY)]}),
    ((NASTY,), {"files": [FILE]}),
    ((NASTY,), {"components": [YES]}),
    ((NASTY,), {"previews": False}),
    ((layouts.Embed(NASTY, NASTY),), {}),
    ((layouts.Message(NASTY),), {"embeds": [CARD], "files": [FILE]}),
]


@pytest.mark.parametrize("prepare", [*NEW, *EDITS])
@pytest.mark.parametrize(("given", "parts"), MANY_FORMS)
async def test_repeated_text_pings_no_role_and_not_everyone(
    world, prepare, given, parts
) -> None:
    send = await prepare(world)

    await send(*given, **parts)

    assert world.discord.pings == []
    # Without this field, Discord would ping them all.
    allowed = read_last(world)["allowed_mentions"]
    assert set(allowed["parse"]) <= {"users"}
    assert not allowed.get("roles")


@pytest.mark.parametrize("prepare", NEW)
@pytest.mark.parametrize(
    "parts", [{"silent": True}, {"poll": POLL}], ids=["silent", "poll"]
)
async def test_what_only_a_new_message_has_pings_nobody_either(
    world, prepare, parts
) -> None:
    send = await prepare(world)

    await send(NASTY, **parts)

    assert world.discord.pings == []


@pytest.mark.parametrize("prepare", [*NEW, *EDITS])
async def test_only_somebody_who_says_so_pings_everyone(
    world, prepare
) -> None:
    send = await prepare(world)

    await send(NASTY, mentions=layouts.Mentions(everyone=True, roles=[7]))

    assert sorted(world.discord.pings) == ["everyone", "roles:7"]


@pytest.mark.parametrize("prepare", NEW)
async def test_a_new_message_can_be_silent(world, prepare) -> None:
    send = await prepare(world)

    await send("Sh!", silent=True, previews=False)

    assert read_last(world)["flags"] == SILENT | HIDDEN


@pytest.mark.parametrize("prepare", EDITS)
async def test_an_edit_can_only_hide_the_previews(world, prepare) -> None:
    send = await prepare(world)
    before = len(world.discord.calls)

    with pytest.raises(errors.InvalidMessageError, match="silent: only"):
        await send("Sh!", silent=True)
    with pytest.raises(errors.InvalidMessageError, match="silent: only"):
        await send(layouts.Message("Sh!", silent=True))
    assert list_sent(world, before) == []
    await send("Sh!", previews=False)

    assert read_last(world)["flags"] == HIDDEN


@pytest.mark.parametrize("prepare", NEW)
async def test_a_new_message_can_ask_people(world, prepare) -> None:
    send = await prepare(world)

    await send("Vote!", poll=POLL)

    assert read_last(world)["poll"]["question"] == {"text": "Where?"}


@pytest.mark.parametrize(
    "prepare", [one for one in EDITS if one is not rest_edit_answer]
)
async def test_an_old_message_cannot_get_a_poll(world, prepare) -> None:
    send = await prepare(world)
    before = len(world.discord.calls)

    with pytest.raises(errors.InvalidMessageError, match="poll: an old"):
        await send("Vote!", poll=POLL)
    assert list_sent(world, before) == []


async def test_the_other_words_of_a_call_stay(world) -> None:
    await world.rest.send_message(
        5, CARD, reply_to=world.old, stickers=[70], tts=True, silent=True
    )

    sent = read_last(world)
    assert sent["tts"] is True
    assert sent["sticker_ids"] == ["70"]
    assert sent["message_reference"]["message_id"]
    assert sent["flags"] == SILENT


async def test_an_answer_without_a_message_has_no_parts(world) -> None:
    world.ada.use("roll")
    token = models.Secret(world.ada.tokens[-1])

    for kind in (5, 6, 9):
        with pytest.raises(ValueError, match=f"kind {kind}"):
            await world.rest.create_answer(1, token, kind, embeds=[CARD])
    assert world.discord.calls == []


# The words that each call has besides those of a message.
_FORUM = (
    "applied_tags, auto_archive_duration, rate_limit_per_user, reason, "
    "stickers, "
)
OWN = dict.fromkeys(WITH_STICKERS, "reply_to, stickers, tts, ") | {
    rest_start_forum_thread: _FORUM,
    channel_create_post: _FORUM,
    rest_create_answer: "private, ",
    rest_send_follow_up: "private, ",
    rest_update: "private, ",
    command_respond: "private, ",
    command_respond_again: "private, ",
    chat_respond: "private, ",
    rest_edit_answer: "message_id, ",
    hook_send: "applied_tags, avatar_url, name, thread_id, thread_name, tts, ",
    hook_edit_message: "thread_id, ",
}


NAMES = {
    rest_start_forum_thread: "start_forum_thread",
    channel_create_post: "start_forum_thread",
    rest_create_answer: "create_answer",
    rest_update: "create_answer",
    rest_send_follow_up: "send_follow_up",
    rest_edit_answer: "edit_answer",
    command_respond: "respond",
    command_respond_again: "respond",
    chat_respond: "respond",
    command_update: "update",
    chat_update: "update",
    button_update: "update",
    rest_edit_message: "edit_message",
    hook_edit_message: "edit_message",
    message_edit: "edit_message",
}


@pytest.mark.parametrize("prepare", [*NEW, *EDITS])
async def test_a_wrong_word_shows_all_words_of_the_call(
    world, prepare
) -> None:
    send = await prepare(world)
    before = len(world.discord.calls)

    with pytest.raises(ValueError, match="no argument 'xyz'") as caught:
        await send("Look", xyz=1)

    assert str(caught.value).endswith(
        f"here. {NAMES.get(prepare, 'send')} takes {OWN.get(prepare, '')}"
        "components, embeds, files, mentions, poll, previews and silent."
    )
    assert list_sent(world, before) == []


@pytest.mark.parametrize(
    ("prepare", "word", "advice"),
    [
        (command_respond, "ephemeral", "Write private=True instead."),
        (chat_respond, "ephemeral", "Write private=True instead."),
        (command_respond, "privat", "Did you mean private?"),
        (hook_send, "username", "Write name= instead."),
        (hook_send, "avatar", "Write avatar_url= instead."),
        (channel_send, "reference", "Write reply_to= instead."),
        (rest_send_message, "reply", "Write reply_to= instead."),
        (user_send, "stiker", "Did you mean stickers?"),
        (rest_edit_message, "view", "Write components=[...] instead."),
        (channel_send, "allowed_mentions", "Write mentions= instead."),
        (command_respond, "attachments", "Write files=[...] instead."),
        (command_respond, "content", "Write the text itself, without "),
        (button_update, "content", "Write the text itself, without "),
        (command_update, "embed", "Did you mean embeds?"),
    ],
)
async def test_a_word_from_elsewhere_shows_the_one_of_phobos(
    world, prepare, word, advice
) -> None:
    send = await prepare(world)

    with pytest.raises(ValueError, match=f"no argument '{word}'") as caught:
        await send("Look", **{word: 1})

    assert f"no argument '{word}' here. {advice}" in str(caught.value)


@pytest.mark.parametrize(
    ("prepare", "word"),
    [
        (rest_edit_message, "ephemeral"),
        (command_respond, "username"),
        (command_respond, "reference"),
        (rest_send, "avatar"),
    ],
)
async def test_nobody_hears_of_a_word_that_the_call_does_not_have(
    world, prepare, word
) -> None:
    send = await prepare(world)

    with pytest.raises(ValueError, match=f"no argument '{word}'") as caught:
        await send("Look", **{word: 1})

    assert "Write" not in str(caught.value)
    assert "Did you mean" not in str(caught.value)


@pytest.mark.parametrize("prepare", EDITS)
async def test_an_embed_that_an_edit_brings_is_shown(world, prepare) -> None:
    send = await prepare(world)

    await send("Look", embeds=[CARD])

    assert read_last(world)["flags"] == 0


@pytest.mark.parametrize("prepare", EDITS)
async def test_an_edit_without_embeds_leaves_the_previews(
    world, prepare
) -> None:
    send = await prepare(world)

    await send("Look")

    assert "flags" not in read_last(world)


async def test_a_message_with_hidden_previews_shows_a_new_embed(world) -> None:
    sent = await world.rest.send(5, "https://example.com", previews=False)
    assert world.discord.channels[5][-1]["flags"] == HIDDEN

    await sent.edit("Look at https://example.com")
    assert world.discord.channels[5][-1]["flags"] == HIDDEN
    await sent.edit("Done", embeds=[CARD])

    assert world.discord.channels[5][-1]["flags"] == 0
