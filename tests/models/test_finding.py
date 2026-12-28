"""One thing among several, by what is in it."""

import datetime
from unittest import mock

import pytest

from phobos import events
from phobos import models

ADA = models.User(id=models.Snowflake(1), username="ada", global_name="Ada")
BOB = models.User(id=models.Snowflake(2), username="bob")
USERS = (ADA, BOB)


def channel(number: int, **fields: object) -> models.Channel:
    made = models.Channel(
        id=models.Snowflake(number), type=models.ChannelType.GUILD_TEXT
    )
    return models.replace(made, **fields)


def test_the_first_that_fits_comes_back() -> None:
    first, second = channel(1, name="chat"), channel(2, name="chat")

    assert models.find([first, second], name="chat") is first


def test_nothing_that_fits_is_none() -> None:
    assert models.find(USERS, username="eve") is None
    assert models.find([], username="ada") is None


def test_all_fields_must_fit() -> None:
    assert models.find(USERS, username="bob", global_name=None) is BOB
    assert models.find(USERS, username="bob", global_name="Bob") is None


def test_a_generator_and_a_property_work_too() -> None:
    assert models.find((each for each in USERS), display_name="Ada") is ADA


def test_an_object_and_its_id_are_the_same() -> None:
    guild = models.Guild(id=models.Snowflake(5), owner_id=BOB.id)
    message = models.decode(
        b'{"id": "7", "channel_id": "8", "author": {"id": "1"}}',
        models.Message,
    )

    assert models.find([guild], owner_id=BOB) is guild
    assert models.find([guild], owner_id=2) is guild
    assert models.find([guild], owner_id=ADA) is None
    assert models.find([message], author=ADA) is message
    assert models.find([message], author=1) is message
    assert models.find([message], author=BOB) is None
    assert models.find([message], author=2) is None


def test_a_wrong_name_is_an_error_that_helps() -> None:
    with pytest.raises(ValueError) as caught:
        models.find(USERS, usernme="ada")

    assert str(caught.value) == (
        "User has no field 'usernme'. Did you mean username?"
    )


@pytest.mark.parametrize("name", ["fetch", "send", "_client", "__class__"])
def test_a_method_or_a_hidden_name_is_no_field(name) -> None:
    with pytest.raises(ValueError, match=f"no field '{name}'"):
        models.find(USERS, **{name: None})


def test_a_wrong_name_beside_a_right_one_is_an_error() -> None:
    with pytest.raises(ValueError, match="'nick'"):
        models.find(USERS, username="eve", nick="Eve")


def test_in_a_mixed_list_only_some_need_the_field() -> None:
    found = models.find([ADA, channel(3, name="chat")], name="chat")

    assert found == channel(3)
    assert models.find([ADA, channel(3, name="chat")], name="hall") is None


def test_objects_of_your_own_can_be_found() -> None:
    class Player:
        """What it has is only known when it is there."""

        def __init__(self, name: str) -> None:
            self.name = name

    ada = Player("ada")

    assert models.find([Player("bob"), ada], name="ada") is ada
    with pytest.raises(ValueError, match="Player has no field 'nam'"):
        models.find([ada], nam="ada")


def test_without_fields_there_is_nothing_to_look_for() -> None:
    with pytest.raises(ValueError, match=r"models\.find\(roles, name="):
        models.find(USERS)


def test_a_mapping_says_where_its_values_are() -> None:
    with pytest.raises(ValueError, match=r"things\.values\(\)"):
        models.find({1: ADA}, username="ada")


def reaction(emoji: models.PartialEmoji) -> events.MessageReactionAdd:
    return events.MessageReactionAdd(
        user_id=ADA.id,
        channel_id=models.Snowflake(8),
        message_id=models.Snowflake(7),
        emoji=emoji,
    )


THUMB = reaction(models.PartialEmoji(name="👍"))
CAT = reaction(models.PartialEmoji(id=models.Snowflake(123), name="cat"))
MESSAGE = models.Message(
    id=models.Snowflake(7),
    channel_id=models.Snowflake(8),
    author=ADA,
    mentions=(ADA, BOB),
)


def test_a_member_stands_for_the_person() -> None:
    member = models.Member(user=ADA)

    assert models.find([THUMB], user_id=member) is THUMB
    assert models.find([MESSAGE], author=member) is MESSAGE
    assert models.find([member], user=member) is member
    assert models.find([member], id=ADA) is member
    assert models.find([member], id=1) is member
    assert models.find([THUMB], user_id=models.Member(user=BOB)) is None
    # Nobody knows who this is, so it is nobody.
    assert models.find([THUMB], user_id=models.Member()) is None


def test_an_emoji_can_be_a_text() -> None:
    both = [THUMB, CAT]

    assert models.find(both, emoji="👍") is THUMB
    assert models.find(both, emoji="<:cat:123>") is CAT
    # Discord does not always say what moves, and a server can rename it.
    assert models.find(both, emoji="<a:kitten:123>") is CAT
    assert models.find(both, emoji=CAT.emoji) is CAT
    assert models.find(both, emoji=123) is CAT
    assert models.find(both, emoji="👎") is None
    assert models.find(both, emoji="<:cat:124>") is None
    assert models.find(both, emoji=124) is None


def test_a_list_is_as_good_as_a_tuple() -> None:
    assert models.find([MESSAGE], mentions=[ADA, BOB]) is MESSAGE
    assert models.find([MESSAGE], mentions=[ADA]) is None


ID_ADVICE = "Give the object, or its ID as a number, such as int(...)."


@pytest.mark.parametrize(
    ("thing", "name", "wanted", "text"),
    [
        (ADA, "id", "1", f"id is an ID, but this is a text. {ID_ADVICE}"),
        (
            models.Member(user=ADA),
            "id",
            "1",
            f"id is an ID, but this is a text. {ID_ADVICE}",
        ),
        (
            MESSAGE,
            "author",
            "1",
            f"author is a person, but this is a text. {ID_ADVICE}",
        ),
        (
            MESSAGE,
            "author",
            models.Role(id=models.Snowflake(1)),
            f"author is a person, but this is a Role. {ID_ADVICE}",
        ),
        (
            MESSAGE,
            "content",
            ADA,
            "content is a text, but this is a person. Write it as a text.",
        ),
        (
            MESSAGE,
            "content",
            5,
            "content is a text, but this is a number. Write it as a text.",
        ),
        (
            MESSAGE,
            "timestamp",
            "2026-12-28",
            "timestamp is a datetime, but this is a text. Give a datetime.",
        ),
        (
            MESSAGE,
            "mentions",
            ADA,
            "mentions is a list, but this is a person. To look into the "
            "list, write a loop with `in`.",
        ),
        (
            MESSAGE,
            "content",
            lambda text: True,
            "content needs a value, but this is a function. Write a loop "
            "instead.",
        ),
        *(
            (
                THUMB,
                "emoji",
                wrong,
                "emoji is an emoji, but this text is none. Write the emoji "
                "itself, such as 👍, or <:name:id> for one that somebody "
                "uploaded.",
            )
            for wrong in ("thumbsup", ":thumbsup:", "cat", "")
        ),
    ],
)
def test_what_can_never_fit_is_an_error(thing, name, wanted, text) -> None:
    with pytest.raises(ValueError) as caught:
        models.find([thing, thing], **{name: wanted})

    assert str(caught.value) == text


def test_the_error_does_not_show_what_somebody_looked_for() -> None:
    """It can be from a person, and an error ends up in the log."""
    with pytest.raises(ValueError) as caught:
        models.find([MESSAGE], author="ada@example.com")

    assert "ada" not in str(caught.value)


def test_what_could_fit_is_no_error() -> None:
    choice = models.CommandChoice(name="Five", value=5)
    channels = [channel(1, name="chat")]

    # Discord takes a text, a number or a whole number here.
    assert models.find([choice], value="5") is None
    assert models.find(channels, topic="fun") is None
    assert models.find(channels, topic=None) is channels[0]
    assert models.find(channels, type=0) is channels[0]
    assert models.find([MESSAGE], author=mock.ANY) is MESSAGE
    assert models.find([MESSAGE], timestamp=mock.ANY) is MESSAGE
    assert models.find([], id="5") is None
    when = datetime.datetime.now(datetime.UTC)
    assert models.find([MESSAGE], timestamp=when) is None


def test_in_a_mixed_list_one_thing_can_fit() -> None:
    server = models.Guild(id=models.Snowflake(1), name="Moon")

    assert models.find([MESSAGE, server], id=1) is server
    assert models.find([MESSAGE, server], content="hi") is None
    # A text can be the name of an invite, and never of a server.
    invite = models.Invite(code="abc")
    assert models.find([server, invite], code="abc") is invite


def test_a_field_of_your_own_class_can_be_anything() -> None:
    class Player:
        """Nobody knows what its fields can hold."""

        def __init__(self, name: str) -> None:
            self.name = name
            self.score: object = 5
            self.jump = len

    ada = Player("ada")

    assert models.find([ada], score="5") is None
    assert models.find([ada], name=5) is None
    assert models.find([ada], jump=len) is ada


def test_one_thing_that_can_fit_is_enough() -> None:
    """Nobody knows what a class of your own has in a field."""

    class Own:
        def __init__(self, content: object) -> None:
            self.content = content

    mine = Own(5)

    assert models.find([MESSAGE, mine], content=5) is mine
    assert models.find([MESSAGE, mine], content=6) is None
