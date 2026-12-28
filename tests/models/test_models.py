"""Discord's objects load, stay hidden where they must, and go back."""

import datetime
import pprint
from typing import Any

import msgspec
import pytest

from models import variables
from phobos import errors
from phobos import events
from phobos import models
from phobos import permissions

MESSAGE = {
    "id": "300",
    "channel_id": "200",
    "author": {"id": "100", "username": "ada"},
    "content": "hi",
}


def read[T](value: object, kind: type[T]) -> T:
    return models.decode(msgspec.json.encode(value), kind)


def test_an_id_knows_its_birthday() -> None:
    born = models.Snowflake(175928847299117063).created_at

    assert born.date() == datetime.date(2016, 4, 30)
    assert born.tzinfo is datetime.UTC


@pytest.mark.parametrize(
    "number", [0, 1, 4_194_304, 175_928_847_299_117_063, (1 << 63) - 1]
)
def test_a_time_gives_the_first_id_of_its_moment(number) -> None:
    born = models.Snowflake(number).created_at

    first = models.Snowflake.from_time(born)

    assert isinstance(first, models.Snowflake)
    assert first.created_at == born
    assert first <= number
    if first:
        before = models.Snowflake(first - 1).created_at
        assert born - before == datetime.timedelta(milliseconds=1)


def test_a_time_can_come_from_any_zone() -> None:
    zone = datetime.timezone(datetime.timedelta(hours=9))
    there = datetime.datetime(2016, 4, 30, 20, 18, 25, 796_999, zone)

    born = models.Snowflake.from_time(there).created_at

    assert born == there.replace(microsecond=796_000)


def test_a_time_from_before_discord_gives_the_smallest_id() -> None:
    moment = datetime.datetime(1999, 1, 1, tzinfo=datetime.UTC)

    assert models.Snowflake.from_time(moment) == 0


def test_a_time_without_a_zone_gives_no_id() -> None:
    with pytest.raises(ValueError, match="no time zone"):
        models.Snowflake.from_time(datetime.datetime(2026, 12, 26))


def test_an_id_is_text_in_json_and_a_number_in_python() -> None:
    user = read({"id": "100", "username": "ada"}, models.User)

    assert user.id == 100
    assert isinstance(user.id, models.Snowflake)
    assert b'"id":"100"' in models.encode(user)
    assert models.encode({models.Snowflake(5): 1}) == b'{"5":1}'


def test_a_message_loads_without_its_optional_fields() -> None:
    message = read(MESSAGE, models.Message)

    assert message.author.username == "ada"
    assert message.attachments == ()
    assert message.components == ()


def test_new_fields_are_ignored() -> None:
    assert read(MESSAGE | {"brand_new": [1]}, models.Message).content == "hi"


def test_a_component_becomes_its_own_class() -> None:
    row = {"type": 1, "components": [{"type": 2, "style": 4, "label": "No"}]}
    message = read(MESSAGE | {"components": [row]}, models.Message)

    (found,) = message.components
    assert isinstance(found, models.ActionRow)
    (button,) = found.components
    assert isinstance(button, models.Button)
    assert button.style is models.ButtonStyle.DANGER
    assert button.label == "No"


def test_an_unknown_component_survives_a_round_trip() -> None:
    strange = {"type": 99, "color": "red"}
    row = {"type": 1, "components": [strange]}
    message = read(MESSAGE | {"components": [strange, row]}, models.Message)

    first, second = message.components
    assert isinstance(first, models.UnknownComponent)
    assert first.type == 99
    assert isinstance(second, models.ActionRow)
    assert isinstance(second.components[0], models.UnknownComponent)
    sent = msgspec.json.decode(models.encode(message))
    assert sent["components"][0] == strange
    assert sent["components"][1]["components"] == [strange]


@pytest.mark.parametrize("broken", [None, 5, "x", [1]])
def test_a_component_that_is_no_object_is_a_clear_error(broken) -> None:
    with pytest.raises(errors.DecodeError, match="component"):
        read(MESSAGE | {"components": [broken]}, models.Message)


def test_an_unknown_number_keeps_its_value() -> None:
    channel = read({"id": "1", "type": 250}, models.Channel)

    assert channel.type == 250
    assert channel.type.name == "UNKNOWN_250"
    assert b'"type":250' in models.encode(channel)


def test_only_the_flag_says_that_a_channel_is_hidden() -> None:
    name = "___hidden___"  # Anyone may give a channel this name.
    hidden = read({"id": "1", "name": name, "flags": 1 << 17}, models.Channel)
    named = read({"id": "1", "name": name, "flags": 0}, models.Channel)

    assert hidden.is_hidden
    assert not named.is_hidden


def test_permissions_arrive_as_text() -> None:
    member = read({"permissions": "6"}, models.Member)

    assert member.permissions == (
        permissions.Permissions.KICK_MEMBERS
        | permissions.Permissions.BAN_MEMBERS
    )


def test_a_secret_never_shows_itself() -> None:
    secret = models.Secret("real-token")
    event = events.VoiceServerUpdate(
        guild_id=models.Snowflake(1), token=secret, endpoint="x"
    )

    shown = [
        repr(secret),
        str(secret),
        f"{secret}",
        "%s" % secret,  # noqa: UP031 - logging formats like this.
        repr(event),
        pprint.pformat(event),
        str(list(event.__rich_repr__())),
    ]
    assert not [text for text in shown if "real-token" in text]
    assert all("Secret('***')" in text for text in shown)
    assert secret.reveal() == "real-token"
    assert models.encode(secret) == b'"real-token"'


def test_a_secret_is_text() -> None:
    raw = {"guild_id": "1", "token": 5}
    with pytest.raises(errors.DecodeError, match="token"):
        read(raw, events.VoiceServerUpdate)


def test_an_error_names_the_field_and_hides_the_value() -> None:
    with pytest.raises(errors.DecodeError, match=r"author\.id") as caught:
        read(MESSAGE | {"author": {"id": "private"}}, models.Message)

    assert "Message" in str(caught.value)
    assert "private" not in str(caught.value)
    assert caught.value.__cause__ is None


def test_an_error_does_not_keep_the_json_with_a_token() -> None:
    raw = b'{"id": "1", "token": "real-token", "type": "broken"}'
    with pytest.raises(errors.DecodeError) as caught:
        models.decode(raw, models.Webhook)

    shown = variables.show(caught.value)
    assert "Webhook" in shown
    assert "real-token" not in shown


def test_a_refused_token_is_not_kept_either() -> None:
    with pytest.raises(ValueError, match="DISCORD_TOKEN") as caught:
        models.Secret.from_token("real-token\n")

    shown = variables.show(caught.value)
    assert "Secret" in shown
    assert "real-token" not in shown


@pytest.mark.parametrize(
    ("token", "text"),
    [
        (
            b"real-token",
            "The token must be a text, but this is bytes. Write "
            "token.decode().",
        ),
        (["real-token"], "The token must be a text, but this is list."),
    ],
    ids=["bytes", "list"],
)
def test_a_token_must_be_a_text(token, text) -> None:
    for form in (token, models.Secret(token)):
        with pytest.raises(ValueError) as caught:
            models.Secret.from_token(form)

        assert str(caught.value) == text
        assert "real-token" not in variables.show(caught.value)


def test_an_error_names_a_type_that_is_no_class() -> None:
    kind: Any = models.User | None
    with pytest.raises(errors.DecodeError, match="User"):
        models.decode(b'{"id": "x"}', kind)


def test_broken_json_is_a_decode_error() -> None:
    with pytest.raises(errors.DecodeError, match="Message"):
        models.decode(b"{", models.Message)


def test_json_that_is_nested_too_deep_is_a_decode_error() -> None:
    with pytest.raises(errors.DecodeError, match="Message"):
        models.decode(b"[" * 100_000 + b"]" * 100_000, models.Message)


def test_objects_cannot_change() -> None:
    user = models.User(id=models.Snowflake(1), username="ada")

    with pytest.raises(AttributeError):
        user.username = "eve"


def test_two_messages_with_one_id_are_the_same_message() -> None:
    before = read(MESSAGE, models.Message)
    after = read(MESSAGE | {"content": "bye"}, models.Message)
    event = read(MESSAGE | {"guild_id": "400"}, events.MessageCreate)
    another = read(MESSAGE | {"id": "301"}, models.Message)

    for same in (after, event):
        assert (before == same, same == before) == (True, True)
        assert (before != same, same != before) == (False, False)
    assert (before == another, before != another) == (False, True)
    assert before in (another, event)
    assert len({before, after, event, another}) == 2


def test_things_of_different_kinds_are_never_the_same() -> None:
    # A server, its first channel and the role of everyone share an ID.
    message = read(MESSAGE, models.Message)
    app = models.Application(id=message.id)

    for other in (app, message.id, None):
        assert (message == other, other == message) == (False, False)
        assert (message != other, other != message) == (True, True)


def test_people_are_shown_by_the_best_name() -> None:
    user = models.User(id=models.Snowflake(1), username="ada")

    assert user.display_name == "ada"
    assert (
        msgspec.structs.replace(user, global_name="Ada").display_name == "Ada"
    )
    assert user.mention == "<@1>"
