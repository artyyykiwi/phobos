"""When two objects are the same person, role or emoji."""

import itertools

import pytest

from phobos import events
from phobos import models

ADA = models.User(id=models.Snowflake(5), username="ada")
BOB = models.User(id=models.Snowflake(6), username="bob")
HERE = models.Member(user=ADA, nick="Ada", roles=(models.Snowflake(5),))
THERE = models.Member(user=ADA)
SOMEBODY = models.Member(nick="Ada")
THUMB = models.PartialEmoji(name="👍")
CAT = models.PartialEmoji(id=models.Snowflake(5), name="cat")

THINGS = (
    ADA,
    events.UserUpdate(id=models.Snowflake(5), username="ada_new"),
    BOB,
    HERE,
    THERE,
    events.GuildMemberAdd(user=ADA, guild_id=models.Snowflake(20)),
    models.Member(user=BOB),
    SOMEBODY,
    models.Member(nick="Ada"),
    models.Member(),
    models.Role(id=models.Snowflake(5)),
    models.Role(id=models.Snowflake(5), name="Pilots"),
    models.Role(id=models.Snowflake(6)),
    models.Guild(id=models.Snowflake(5)),
    models.Snowflake(5),
    5,
    6,
    "5",
    THUMB,
    models.PartialEmoji(name="👍", animated=True),
    models.Emoji(name="👍"),
    models.PartialEmoji(name="👎"),
    CAT,
    models.PartialEmoji(id=models.Snowflake(5), name="old_cat"),
    models.Emoji(id=models.Snowflake(5), name="cat", managed=True),
    models.PartialEmoji(id=models.Snowflake(6), name="cat"),
    models.PartialEmoji(),
    "👍",
    "👎",
    "cat",
    "<:cat:5>",
    "",
    None,
)
"""Everything that could be mixed up. The number 5 is in many of them."""


def test_equal_things_have_equal_hashes() -> None:
    for one, other in itertools.product(THINGS, repeat=2):
        same = one == other
        assert (other == one) == same, (one, other)
        assert (one != other) != same, (one, other)
        if same:
            assert hash(one) == hash(other), (one, other)


def test_a_member_is_the_same_person_as_the_user() -> None:
    assert HERE == ADA
    assert ADA == HERE
    assert BOB != HERE
    assert HERE in (BOB, ADA)
    assert {HERE, ADA} == {ADA}


def test_a_member_is_the_same_person_in_every_server() -> None:
    old = models.Member(user=ADA, nick="Ada")

    assert old == HERE
    assert old == THERE
    assert old != models.Member(user=BOB, nick="Ada")
    assert old == events.GuildMemberAdd(user=ADA, guild_id=20)


def test_nobody_knows_who_a_member_without_a_user_is() -> None:
    assert HERE != SOMEBODY
    assert SOMEBODY != HERE
    assert ADA != SOMEBODY
    assert models.Member() != SOMEBODY


def test_a_role_is_the_same_as_its_id() -> None:
    pilots = models.Role(id=models.Snowflake(5), name="Pilots")
    others = models.Role(id=models.Snowflake(6), name="Others")
    colors: dict[object, str] = {pilots: "blue"}

    assert pilots in HERE.roles
    assert others not in HERE.roles
    assert pilots == 5
    assert pilots != 6
    assert colors[5] == "blue"


def test_a_role_is_not_the_server_with_the_same_id() -> None:
    everyone = models.Role(id=models.Snowflake(20))
    guild = models.Guild(id=models.Snowflake(20))

    assert everyone != guild
    assert guild != everyone
    assert guild != 20


def test_a_normal_emoji_is_the_same_as_its_text() -> None:
    event = events.MessageReactionAdd(
        user_id=1, channel_id=2, message_id=3, emoji=THUMB
    )
    votes: dict[object, int] = {"👍": 1}

    assert event.emoji == "👍"
    assert event.emoji != "👎"
    assert event.emoji in ("👍", "👎")
    assert votes[event.emoji] == 1


@pytest.mark.parametrize("text", ["cat", "<:cat:5>", "cat:5", "5", ""])
def test_an_uploaded_emoji_is_never_the_same_as_a_text(text: str) -> None:
    # The hash of the text could not be the hash of the emoji.
    assert text != CAT


def test_an_uploaded_emoji_goes_by_its_id() -> None:
    """A server can rename it, and Discord leaves the name out at times."""
    whole = models.Emoji(id=models.Snowflake(5), name="kitten")

    assert whole == CAT
    assert models.PartialEmoji(id=models.Snowflake(5)) == CAT
    assert models.PartialEmoji(id=models.Snowflake(6), name="cat") != CAT
    assert models.PartialEmoji(name="cat") != CAT


def test_a_deleted_emoji_is_no_text() -> None:
    assert models.PartialEmoji() not in ("", "None")
