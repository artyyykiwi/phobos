"""How an object looks in a text, and how old it is."""

import datetime
import inspect

import pytest
import rich.pretty

from phobos import errors
from phobos import events
from phobos import models
from phobos.models.basics import mentions
from phobos.models.basics import unique

# Discord's own example, and the moment that it gives for it.
ID = models.Snowflake(175928847299117063)
MADE = datetime.datetime(2016, 4, 30, 11, 18, 25, 796000, datetime.UTC)

ADA = models.User(id=ID, username="ada", email="ada@example.com")


def list_models() -> list[type]:
    """Lists every model and every event."""
    return [
        kind
        for part in (models, events)
        for name in part.__all__
        if isinstance(kind := getattr(part, name), type)
        and issubclass(kind, models.Model)
    ]


# What a text shows.


@pytest.mark.parametrize(
    ("thing", "text"),
    [
        (ADA, f"<@{ID}>"),
        (models.Member(user=ADA), f"<@{ID}>"),
        (models.Role(id=ID, name="Mods"), f"<@&{ID}>"),
        (models.Channel(id=ID, name="general"), f"<#{ID}>"),
        (models.ChannelMention(id=ID), f"<#{ID}>"),
        (models.Emoji(id=ID, name="cat"), f"<:cat:{ID}>"),
        (models.PartialEmoji(name="🐈"), "🐈"),
        (models.ApplicationCommand(id=ID, name="ban"), f"</ban:{ID}>"),
        (models.Guild(id=ID, name="Cats"), "Cats"),
    ],
    ids=lambda value: type(value).__name__,
)
def test_a_text_shows_what_people_should_see(thing, text) -> None:
    assert f"{thing}" == str(thing) == text
    if not isinstance(thing, models.Guild):
        assert str(thing) == thing.mention


def test_everything_with_a_mention_shows_it() -> None:
    missing = [
        kind.__name__
        for kind in list_models()
        if isinstance(getattr(kind, "mention", None), property)
        and kind.__str__ is not mentions.Mentionable.__str__
    ]

    assert missing == []


@pytest.mark.parametrize(
    ("thing", "text"),
    [
        (models.Member(nick="Countess"), "Countess"),
        (models.Member(), "Member"),
        (models.ApplicationCommand(name="ban"), "/ban"),
        (
            models.ApplicationCommand(
                name="Report", type=models.CommandType.USER, id=ID
            ),
            "Report",
        ),
        (models.Guild(id=ID, unavailable=True), f"Guild {ID}"),
    ],
)
def test_without_a_mention_the_text_is_still_short(thing, text) -> None:
    assert str(thing) == text


def test_an_event_looks_like_what_it_is_about(read) -> None:
    server = {"id": str(ID), "name": "Cats", "unavailable": False}
    person = {"user": {"id": str(ID), "username": "ada"}, "guild_id": "5"}

    assert str(read("GUILD_CREATE", server)) == "Cats"
    assert str(read("GUILD_MEMBER_ADD", person)) == f"<@{ID}>"


def test_no_address_of_a_person_gets_into_a_log(read) -> None:
    raw = {"id": str(ID), "username": "ada", "email": "ada@example.com"}
    people = [
        ADA,
        read("USER_UPDATE", raw),
        models.OpenIDUserInformation(id=ID, email="ada@example.com"),
        models.Member(user=ADA),
        [ADA],
    ]

    for one in people:
        for text in (repr(one), str(one), rich.pretty.pretty_repr(one)):
            assert "example.com" not in text
    assert ADA.email == "ada@example.com"


def test_repr_still_shows_all_the_rest() -> None:
    text = repr(ADA)

    assert text.startswith(f"User(id={ID}, username='ada', ")
    assert text.endswith(")")
    others = [name for name in ADA.__struct_fields__ if name != "email"]
    assert [name for name in others if f"{name}=" not in text] == []


# When it was made.


@pytest.mark.parametrize(
    "thing",
    [
        ADA,
        models.Member(user=ADA),
        models.Guild(id=ID),
        models.Role(id=ID),
        models.Channel(id=ID),
        models.Attachment(id=ID),
        models.Emoji(id=ID),
        models.PartialEmoji(id=ID),
        models.ApplicationCommand(name="ban", id=ID),
    ],
    ids=lambda value: type(value).__name__,
)
def test_an_id_says_when_something_was_made(thing) -> None:
    assert thing.created_at == MADE


def test_what_has_no_id_was_never_made() -> None:
    assert models.PartialEmoji(name="🐈").created_at is None
    assert models.ApplicationCommand(name="ban").created_at is None


def test_a_field_of_discord_wins(decode) -> None:
    raw = {"id": str(ID), "created_at": "2026-12-01T00:00:00+00:00"}
    known = decode(raw, models.GuildJoinRequest)

    assert known.created_at == datetime.datetime(
        2026, 12, 1, tzinfo=datetime.UTC
    )
    assert decode({"id": str(ID)}, models.GuildJoinRequest).created_at is None
    # It is still compared by its ID.
    assert known == models.GuildJoinRequest(id=ID)
    assert len({known, models.GuildJoinRequest(id=ID)}) == 1


def test_no_field_hides_a_new_name() -> None:
    names = {"id", "created_at", "has_role", "typing", "read", "save"}
    for kind in list_models():
        for name in names & {*kind.__struct_fields__}:
            # Else a field would replace what a base class promises.
            bases = [
                vars(base)[name]
                for base in kind.__mro__[1:]
                if name in vars(base)
            ]
            assert not any(
                isinstance(one, property) or inspect.isfunction(one)
                for one in bases
            ), (kind, name)


# A member.


def test_a_member_has_the_id_of_the_person() -> None:
    member = models.Member(user=ADA)

    assert member.id == member.user_id == ADA.id

    with pytest.raises(errors.NotConnectedError, match="without `user`"):
        assert models.Member().id
    with pytest.raises(errors.NotConnectedError, match="without `user`"):
        assert models.Member().created_at


def test_a_member_knows_the_own_roles(decode) -> None:
    raw = {"user": {"id": "7", "username": "ada"}, "roles": ["5", "6"]}
    member = decode(raw, models.Member, 20)

    assert member.has_role(5)
    assert member.has_role(models.Role(id=models.Snowflake(6)))
    assert not member.has_role(7)
    # Everybody has the role of the server, and Discord leaves it out.
    assert member.has_role(20)
    assert not models.Member(user=ADA).has_role(20)


@pytest.mark.parametrize("wrong", ["Mods", "5", ADA, None, models.Member()])
def test_only_a_role_can_be_a_role(wrong) -> None:
    with pytest.raises(ValueError, match=r"models\.Role or its ID"):
        models.Member(user=ADA).has_role(wrong)


@pytest.fixture
def member(decode) -> models.Member:
    return decode(
        {"user": {"id": "7", "username": "ada"}, "roles": []},
        models.Member,
        20,
    )


async def test_a_member_can_be_in_a_call(client, member) -> None:
    state = models.VoiceState(user_id=models.Snowflake(7))
    client.answer = state

    assert await member.fetch_voice_state() is state

    assert client.last == ("get_user_voice_state", 20, 7)


async def test_a_member_in_no_call_is_no_error(client, member) -> None:
    def refuse(name: str) -> None:
        raise errors.NotFoundError(
            "GET /x", status=404, code=10065, text="Unknown Voice State"
        )

    client.answer = refuse

    assert await member.fetch_voice_state() is None


async def test_any_other_error_is_one(client, member) -> None:
    def refuse(name: str) -> None:
        raise errors.NotFoundError(
            "GET /x", status=404, code=10004, text="Unknown Guild"
        )

    client.answer = refuse

    with pytest.raises(errors.NotFoundError, match="Unknown Guild"):
        await member.fetch_voice_state()


# An object where only an ID was possible.


async def test_a_channel_goes_into_a_category(client) -> None:
    category = models.Channel(id=models.Snowflake(8))
    channel = models.connect(models.Channel(id=ID), client)
    guild = models.connect(models.Guild(id=models.Snowflake(20)), client)

    await channel.edit(parent_id=category)
    assert client.last == ("modify_channel", ID, {"parent_id": 8})
    await guild.create_channel(name="new", parent_id=category)
    assert client.last == (
        "create_guild_channel",
        20,
        {"name": "new", "parent_id": 8},
    )

    await channel.edit(parent_id=None)
    assert client.calls[-1][2]["parent_id"] is None
    await channel.edit(name="x")
    assert client.last == ("modify_channel", ID, {"name": "x"})


def test_an_id_that_is_optional_passes_through() -> None:
    assert unique.find_optional_id(ADA) == ID
    assert unique.find_optional_id(5) == 5
    assert unique.find_optional_id(None) is None
