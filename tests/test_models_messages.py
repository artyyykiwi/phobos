"""Messages, and everything that can stand on one."""

import datetime

import msgspec
import pytest

from phobos import errors
from phobos import events
from phobos import models

MESSAGE: dict[str, object] = {
    "id": "300",
    "channel_id": "200",
    "author": {"id": "100", "username": "ada"},
}


def read[T](value: object, kind: type[T]) -> T:
    return models.decode(msgspec.json.encode(value), kind)


def read_message(**fields: object) -> models.Message:
    return read(MESSAGE | fields, models.Message)


# The message that another one answers.


def test_a_reply_has_the_message_that_it_answers() -> None:
    reply = read_message(
        type=19, referenced_message=MESSAGE | {"id": "299", "content": "hi"}
    )

    assert reply.is_reply
    assert reply.referenced_message is not None
    assert reply.referenced_message.content == "hi"
    assert not reply.is_reference_gone


def test_a_deleted_message_is_not_the_same_as_no_message() -> None:
    ordinary = read_message()
    answers_a_deleted_one = read_message(type=19, referenced_message=None)

    assert ordinary.referenced_message is None
    assert answers_a_deleted_one.referenced_message is None
    assert not ordinary.is_reference_gone
    assert answers_a_deleted_one.is_reference_gone


def test_what_discord_did_not_say_stays_unsaid_in_json() -> None:
    ordinary = models.encode(read_message())
    answers_a_deleted_one = models.encode(
        read_message(referenced_message=None)
    )

    assert b"referenced_message" not in ordinary
    assert b'"referenced_message":null' in answers_a_deleted_one


@pytest.mark.parametrize("number", [0, 6, 18, 46])
def test_not_everything_with_a_reference_is_a_reply(number: int) -> None:
    message = read_message(type=number, message_reference={"channel_id": "9"})

    assert not message.is_reply
    assert not message.is_forward


# Forwarded messages.


def test_a_forward_carries_a_copy_without_an_author() -> None:
    forward = read_message(
        flags=1 << 14,
        message_reference={
            "type": 1,
            "message_id": "7",
            "channel_id": "8",
            "guild_id": "9",
        },
        message_snapshots=[
            {
                "message": {
                    "type": 0,
                    "content": "the original",
                    "timestamp": "2026-12-26T10:00:00+00:00",
                    "edited_timestamp": None,
                    "flags": 0,
                    "attachments": [{"id": "5", "filename": "cat.png"}],
                    "mentions": [{"id": "100", "username": "ada"}],
                }
            }
        ],
    )

    assert forward.is_forward
    assert not forward.is_reply
    assert forward.content == ""
    (snapshot,) = forward.message_snapshots
    assert snapshot.message.content == "the original"
    assert snapshot.message.attachments[0].filename == "cat.png"
    assert snapshot.message.mentions[0].username == "ada"
    assert not hasattr(snapshot.message, "author")


# Links.


@pytest.mark.parametrize(
    ("fields", "url"),
    [
        (
            {"guild_id": "400", "channel_type": 0},
            "https://discord.com/channels/400/200/300",
        ),
        ({"channel_type": 1}, "https://discord.com/channels/@me/200/300"),
        ({"channel_type": 3}, "https://discord.com/channels/@me/200/300"),
        # An answer that only one person sees has no server.
        ({"channel_type": 0, "flags": 64}, None),
        # A REST call does not say where the message is.
        ({}, None),
    ],
)
def test_a_message_has_a_link_if_its_place_is_certain(
    fields: dict[str, object], url: str | None
) -> None:
    assert read_message(**fields).jump_url == url
    assert read(MESSAGE | fields, events.MessageCreate).jump_url == url


def test_a_message_from_a_call_has_a_link_when_you_name_the_server() -> None:
    message = read_message()

    assert message.find_jump_url(400) == (
        "https://discord.com/channels/400/200/300"
    )
    assert message.find_jump_url(models.Snowflake(400)) == (
        message.find_jump_url(400)
    )
    assert message.find_jump_url(None) == (
        "https://discord.com/channels/@me/200/300"
    )


@pytest.mark.parametrize(
    ("reference", "url"),
    [
        (
            {"message_id": "7", "channel_id": "8", "guild_id": "9"},
            "https://discord.com/channels/9/8/7",
        ),
        (
            {"message_id": "7", "channel_id": "8"},
            "https://discord.com/channels/@me/8/7",
        ),
        # It is about a whole channel, such as a new thread.
        ({"channel_id": "8", "guild_id": "9"}, None),
        ({}, None),
    ],
)
def test_a_reference_has_a_link(
    reference: dict[str, object], url: str | None
) -> None:
    assert read(reference, models.MessageReference).jump_url == url


# Types and flags.


def test_flags_say_who_sees_a_message_and_what_it_is() -> None:
    ordinary = read_message()
    private = read_message(flags=64)
    spoken = read_message(flags=1 << 13 | 1 << 60)

    assert not ordinary.is_private
    assert not ordinary.is_voice_message
    assert private.is_private
    assert not private.is_voice_message
    assert spoken.is_voice_message
    assert spoken.flags.value == 1 << 13 | 1 << 60


def test_some_messages_stay_forever() -> None:
    permanent = {kind for kind in models.MessageType if not kind.is_deletable}

    assert permanent == {1, 2, 3, 4, 5, 21}
    assert models.convert(9_999, models.MessageType).is_deletable


def test_a_mention_in_an_event_knows_the_member() -> None:
    message = read_message(
        mentions=[
            {"id": "1", "username": "ada", "member": {"nick": "Countess"}},
            {"id": "2", "username": "bob"},
        ]
    )

    ada, bob = message.mentions
    assert ada.member is not None
    assert ada.member.nick == "Countess"
    assert bob.member is None
    assert ada.mention == "<@1>"


def test_the_member_in_a_mention_knows_who_it_is() -> None:
    person = {"id": "1", "username": "ada", "avatar": "abc"}
    message = read_message(mentions=[person | {"member": {"nick": None}}])

    member = message.mentions[0].member
    assert member is not None
    assert member.user is not None
    assert type(member.user) is models.User
    assert member.display_name == "ada"
    assert member.mention == "<@1>"
    assert member.find_avatar_url(400) == member.user.avatar_url


@pytest.mark.parametrize("nonce", [123, "123", "a word"])
def test_a_nonce_comes_back_as_the_sender_wrote_it(nonce: int | str) -> None:
    message = read_message(nonce=nonce)

    assert message.nonce == nonce
    assert type(message.nonce) is type(nonce)


def test_a_form_knows_the_button_that_opened_it() -> None:
    message = read_message(
        interaction_metadata={
            "id": "1",
            "type": 5,
            "user": {"id": "100"},
            "authorizing_integration_owners": {"0": "0", "1": "100"},
            "triggering_interaction_metadata": {
                "id": "2",
                "type": 3,
                "user": {"id": "100"},
                "interacted_message_id": "299",
            },
        }
    )

    form = message.interaction_metadata
    assert form is not None
    assert form.type == models.InteractionType.MODAL_SUBMIT
    assert form.authorizing_integration_owners == {
        models.ApplicationIntegrationType.GUILD_INSTALL: 0,
        models.ApplicationIntegrationType.USER_INSTALL: 100,
    }
    button = form.triggering_interaction_metadata
    assert button is not None
    assert button.type == models.InteractionType.MESSAGE_COMPONENT
    assert button.interacted_message_id == 299


# Files.


@pytest.mark.parametrize(
    ("file", "hidden"),
    [
        ({"filename": "cat.png"}, False),
        ({"filename": "cat.png", "flags": 1 << 3}, True),
        ({"filename": "SPOILER_cat.png"}, True),
        ({"filename": "no_SPOILER_.png", "flags": 1 << 5}, False),
    ],
)
def test_a_spoiler_has_a_flag_or_a_name(
    file: dict[str, object], hidden: bool
) -> None:
    assert read({"id": "1"} | file, models.Attachment).is_spoiler is hidden


@pytest.mark.parametrize(
    ("flags", "sensitive"),
    [(0, False), (1 << 5, False), (1 << 4, True), (1 << 6, True), (1 << 7, 1)],
)
def test_what_discord_flagged_is_easy_to_find(
    flags: int, sensitive: bool
) -> None:
    file = read({"id": "1", "flags": flags}, models.Attachment)
    embed = read({"flags": flags}, models.Embed)

    assert file.is_sensitive == sensitive
    assert embed.is_sensitive == sensitive


def test_a_voice_message_knows_its_length() -> None:
    file = read(
        {"id": "1", "duration_secs": 2.5, "waveform": "AAE="},
        models.Attachment,
    )

    assert file.duration_seconds == 2.5
    assert b'"duration_secs":2.5' in models.encode(file)


# Embeds.


def test_an_embed_may_have_null_instead_of_flags() -> None:
    message = read_message(embeds=[{"type": "link", "flags": None}])

    assert message.embeds[0].type is models.EmbedType.LINK
    assert not message.embeds[0].is_sensitive


def test_a_preview_can_be_made_of_components() -> None:
    text = {"type": 10, "content": "hi"}
    embed = read(
        {
            "type": "components",
            "components": [{"type": 17, "components": [text]}],
        },
        models.Embed,
    )

    assert embed.components == (
        models.Container(components=(models.TextDisplay(content="hi"),)),
    )


def make_result(**values: str) -> models.Embed:
    fields = [{"name": name, "value": text} for name, text in values.items()]
    return read({"type": "poll_result", "fields": fields}, models.Embed)


def test_the_end_of_a_poll_has_numbers_and_not_text() -> None:
    result = make_result(
        poll_question_text="Tea or coffee?",
        victor_answer_votes="12",
        total_votes="20",
        victor_answer_id="2",
        victor_answer_text="Coffee",
        victor_answer_emoji_id="5",
        victor_answer_emoji_name="cup",
        victor_answer_emoji_animated="true",
    ).poll_result

    assert result is not None
    assert result.poll_question_text == "Tea or coffee?"
    assert (result.victor_answer_votes, result.total_votes) == (12, 20)
    assert result.victor_answer_id == 2
    assert result.victor_answer_emoji is not None
    assert result.victor_answer_emoji.mention == "<a:cup:5>"


def test_a_poll_can_end_without_a_winner() -> None:
    result = make_result(
        poll_question_text="Tea or coffee?",
        victor_answer_votes="0",
        total_votes="0",
    ).poll_result

    assert result is not None
    assert result.victor_answer_id is None
    assert result.victor_answer_emoji is None


def test_a_normal_emoji_of_a_winner_has_only_a_name() -> None:
    result = make_result(victor_answer_emoji_name="🍵").poll_result

    assert result is not None
    assert result.victor_answer_emoji == models.PartialEmoji(name="🍵")


def test_other_embeds_are_no_result() -> None:
    assert read({"type": "rich"}, models.Embed).poll_result is None
    assert read({}, models.Embed).poll_result is None


def test_a_broken_result_does_not_show_what_people_wrote() -> None:
    embed = make_result(poll_question_text="private", total_votes="private")

    with pytest.raises(errors.DecodeError, match="total_votes") as caught:
        _ = embed.poll_result

    assert "private" not in str(caught.value)


# Polls.


def test_votes_that_discord_did_not_count_are_not_zero_votes() -> None:
    unknown = read({"answers": [{"answer_id": 1}]}, models.Poll)
    known = read(
        {
            "results": {
                "is_finalized": True,
                "answer_counts": [{"id": 2, "count": 3, "me_voted": False}],
            }
        },
        models.Poll,
    )

    assert unknown.results is None
    assert known.results is not None
    assert known.results.count_votes(2) == 3
    assert known.results.count_votes(1) == 0  # Discord leaves it out.


# Search.


def test_a_search_gives_only_what_matches() -> None:
    results = read(
        {
            "total_results": 2,
            "messages": [
                [MESSAGE | {"hit": False}, MESSAGE | {"id": "301"}],
                [MESSAGE | {"id": "302", "hit": True}],
            ],
            "threads": None,
            "members": None,
        },
        models.MessageSearchResults,
    )

    assert [message.id for message in results.hits] == [301, 302]


def test_a_search_can_leave_things_out() -> None:
    assert f"-{models.SearchHasType.LINK}" == "-link"
    assert f"-{models.SearchAuthorType.BOT}" == "-bot"


def test_a_pin_knows_its_moment() -> None:
    pins = read(
        {
            "items": [
                {"pinned_at": "2026-12-26T10:00:00Z", "message": MESSAGE}
            ],
            "has_more": True,
        },
        models.ChannelPins,
    )

    assert pins.has_more
    assert pins.items[0].message.id == 300
    assert pins.items[0].pinned_at == datetime.datetime(
        2026, 12, 26, 10, tzinfo=datetime.UTC
    )


def test_the_same_person_is_equal_however_much_discord_told() -> None:
    me = models.User(id=models.Snowflake(100), username="ada", bot=True)
    message = read_message(mentions=[{"id": "100", "member": {}}])

    assert message.author == me
    assert me in message.mentions
    assert models.User(id=models.Snowflake(1)) not in message.mentions
