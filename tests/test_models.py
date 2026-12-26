"""Discord's objects load, stay hidden where they must, and go back."""

import datetime
import pprint

import msgspec
import pytest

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

    match message.components:
        case (models.ActionRow(components=(models.Button() as button,)),):
            assert button.style is models.ButtonStyle.DANGER
            assert button.label == "No"
        case other:
            pytest.fail(f"{other}")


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


def test_a_hidden_channel_says_so() -> None:
    hidden = read(
        {"id": "1", "type": 0, "name": "___hidden___"}, models.Channel
    )
    normal = read({"id": "1", "type": 0, "name": "general"}, models.Channel)

    flagged = read({"id": "1", "type": 0, "flags": 1 << 17}, models.Channel)

    assert hidden.is_hidden
    assert flagged.is_hidden
    assert not normal.is_hidden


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


def test_people_are_shown_by_the_best_name() -> None:
    user = models.User(id=models.Snowflake(1), username="ada")

    assert user.display_name == "ada"
    assert (
        msgspec.structs.replace(user, global_name="Ada").display_name == "Ada"
    )
    assert user.mention == "<@1>"
