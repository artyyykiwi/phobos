"""Tests can see answers that change or go, and set who may do what."""

import pytest

from phobos import commands
from phobos import errors
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import testing

P = permissions.Permissions
ADA = models.User(id=models.Snowflake(7), username="ada")


def role(number: int, position: int, **more) -> models.Role:
    return models.Role(id=models.Snowflake(number), position=position, **more)


# Answers that change or go.


@commands.command()
async def work(context: interactions.Context) -> None:
    """Work for a while."""
    answer = await context.respond("Working ...", private=True)
    await context.respond("Beside it")
    await answer.edit("Finished.", embeds=[layouts.Embed("Report")])


async def test_a_test_sees_the_last_look_of_an_answer() -> None:
    first, second = await testing.run(work)

    assert first.content == "Finished."
    assert first.message.embeds == (layouts.Embed("Report"),)
    assert first.is_private
    assert not first.is_deleted
    assert second.content == "Beside it"
    assert await testing.say("!work", work) == ["Finished.", "Beside it"]


async def test_a_test_sees_that_an_answer_is_deleted() -> None:
    @commands.command()
    async def clean(context: interactions.Context) -> None:
        """Delete things."""
        await context.respond("One")
        second = await context.respond("Two")
        await context.respond("Three")
        await second.delete()
        await context.delete()
        await context.update("Four")

    answers = await testing.run(clean)

    assert [(one.content, one.is_deleted) for one in answers] == [
        ("One", True),
        ("Two", True),
        ("Three", False),
        ("Four", False),
    ]
    # In chat, only what people still see.
    assert await testing.say("!clean", clean) == ["Three", "Four"]


async def test_after_a_private_answer_an_update_stays_private() -> None:
    context = testing.FakeContext()

    await context.respond("Secret", private=True)
    await context.delete()
    await context.respond("For all")
    await context.update("Secret, again")

    assert [one.is_private for one in context.answers] == [True, False, True]


async def test_a_deleted_answer_is_gone() -> None:
    context = testing.FakeContext()
    answer = await context.respond("One")
    await answer.delete()

    for call in (
        lambda: answer.edit("Two"),
        answer.delete,
        answer.fetch_message,
    ):
        with pytest.raises(errors.NotFoundError, match="Unknown Message"):
            await call()


async def test_an_edit_has_the_limits_of_the_real_one() -> None:
    answer = await testing.FakeContext().respond("One")

    with pytest.raises(errors.InvalidMessageError, match="silent"):
        await answer.edit("Two", silent=True)
    with pytest.raises(errors.InvalidMessageError, match="2001"):
        await answer.edit("x" * 2001)


async def test_without_an_answer_there_is_nothing_to_delete() -> None:
    context = testing.FakeContext()

    with pytest.raises(errors.CommandError, match=r"context\.respond"):
        await context.delete()
    await context.respond("One")
    context.start_again()
    with pytest.raises(errors.CommandError, match=r"context\.respond"):
        await context.delete()


async def test_the_message_of_an_answer_can_act() -> None:
    context = testing.FakeContext(channel_id=9)
    answer = await context.respond("Tea?", embeds=[layouts.Embed("Cup")])
    other = await context.respond("Secret", private=True)

    message = await answer.fetch_message()
    await message.react("\N{HOT BEVERAGE}")

    assert (message.content, message.embeds[0].title) == ("Tea?", "Cup")
    assert message.channel_id == 9
    assert message.id == (await answer.fetch_message()).id
    secret = await other.fetch_message()
    assert secret.id != message.id
    assert models.MessageFlags.EPHEMERAL in secret.flags
    (call,) = context.rest.calls
    assert call.arguments[:2] == (9, message.id)
    assert (await message.fetch_guild()).id == 2


# A click.


async def test_a_message_makes_it_a_click() -> None:
    poster = testing.message("Sure?")
    secret = models.replace(poster, flags=models.MessageFlags.EPHEMERAL)
    context = testing.FakeContext(message=secret)

    assert context.message is not None
    await context.message.react("\N{HOT BEVERAGE}")  # It can act.
    await context.respond("Beside it")
    await context.update("Yes")
    assert context.answers == [
        testing.Answer(message=layouts.Message(content="Beside it")),
        testing.Answer(
            message=layouts.Message(content="Yes"), is_private=True
        ),
    ]
    await context.delete()

    assert [one.is_deleted for one in context.answers] == [False, True]
    with pytest.raises(errors.NotFoundError):
        await context.update("No")


async def test_a_button_can_close_its_message() -> None:
    context = testing.FakeContext(message=testing.message("Sure?"))

    await context.delete()

    assert context.is_answered
    (closed,) = context.answers
    assert (closed.content, closed.is_deleted) == ("Sure?", True)


async def test_in_chat_the_message_is_the_one_with_the_command() -> None:
    read: list[str] = []

    @commands.command()
    async def echo(context: interactions.Context) -> None:
        """Read the message."""
        assert context.message is not None
        read.append(context.message.content)
        await context.update("Hello")

    context = testing.FakeContext()

    assert context.message is None
    assert await testing.say("!echo", echo, context=context) == ["Hello"]
    assert read == ["!echo"]
    assert context.message is None


# Who may do what.


@commands.command()
async def kick(context: interactions.Context, who: models.Member) -> None:
    """Kick somebody."""
    await context.check_rank(who)
    await who.kick()
    await context.respond("Gone.")


async def test_the_example_from_the_docs() -> None:
    pilots, cadets = role(11, 2), role(12, 1)
    bob = models.User(id=models.Snowflake(8), username="bob")
    cadet = models.Member(user=bob, roles=(cadets.id,))
    home = models.Guild(id=models.Snowflake(20), roles=(pilots, cadets))
    pilot = testing.FakeContext(roles=[pilots], guild=home)
    equal = testing.FakeContext(roles=[cadets], guild=home)

    (done,) = await testing.run(kick, pilot, who=cadet)
    (refused,) = await testing.run(kick, equal, who=cadet)

    assert done.content == "Gone."
    assert [(call.name, call.arguments) for call in pilot.rest.calls] == [
        ("get_guild", (20,)),
        ("remove_guild_member", (20, 8)),
    ]
    assert "stands below you" in refused.content
    assert refused.is_private


async def test_without_roles_only_the_owner_stands_above() -> None:
    nobody = models.Member(user=ADA)
    owned = models.Guild(id=models.Snowflake(20), owner_id=ADA.id)

    (refused,) = await testing.run(kick, who=nobody)
    (done,) = await testing.run(
        kick,
        testing.FakeContext(user=ADA, guild=owned),
        who=models.Member(user=models.User(id=models.Snowflake(8))),
    )

    assert "stands below you" in refused.content
    assert done.content == "Gone."


async def test_the_server_of_a_context_is_whole() -> None:
    mods = role(11, 3, permissions=P.KICK_MEMBERS)
    context = testing.FakeContext(user=ADA, roles=[mods])

    guild = await context.fetch_guild()

    assert context.member is not None
    assert context.member.roles == (mods.id,)
    assert [one.name for one in guild.find_roles(context.member)] == [
        "",
        "@everyone",
    ]
    assert guild.find_permissions(context.member) == P.KICK_MEMBERS
    assert guild.owner_id not in (None, ADA.id)


async def test_a_role_of_the_server_is_not_written_twice() -> None:
    mods = role(11, 3)
    everyone = role(20, 0, permissions=P.SEND_MESSAGES)
    home = models.Guild(id=models.Snowflake(20), roles=(everyone, mods))
    context = testing.FakeContext(roles=[mods], guild=home)

    guild = await context.fetch_guild()

    assert (context.guild_id, guild.id) == (20, 20)
    assert sorted(one.id for one in guild.roles) == [11, 20]
    assert context.member is not None
    assert guild.find_permissions(context.member) == P.SEND_MESSAGES


async def test_the_bot_may_do_everything_unless_the_test_says_no() -> None:
    @commands.command(checks=[hooks.BotNeeds(P.BAN_MEMBERS)])
    async def ban(context: interactions.Context) -> None:
        """Ban."""
        await context.respond("Gone.")

    weak = testing.FakeContext(bot_allowed=P.SEND_MESSAGES)

    assert (await testing.run(ban))[0].content == "Gone."
    assert (await testing.run(ban, weak))[0].content == (
        "I need these permissions: Ban Members."
    )
    assert await testing.say("!ban", ban, context=weak) == [
        "I need these permissions: Ban Members."
    ]


async def test_the_context_knows_its_channel_and_the_language() -> None:
    forum = models.Channel(
        id=models.Snowflake(9),
        type=models.ChannelType.GUILD_FORUM,
        name="help",
    )
    plain = testing.FakeContext(channel_id=4)
    direct = testing.FakeContext(guild_id=None)
    given = testing.FakeContext(channel=forum, locale=models.Locale.GERMAN)

    text, direct_message, posts = [
        await context.fetch_channel() for context in (plain, direct, given)
    ]

    assert (text.id, text.type) == (4, models.ChannelType.GUILD_TEXT)
    assert text.guild_id == 2
    assert direct_message.type is models.ChannelType.DM
    assert (posts.name, given.channel_id) == ("help", 9)
    assert given.locale is models.Locale.GERMAN
    assert plain.locale is None
    await posts.edit(name="questions")
    (call,) = given.rest.calls
    assert (call.name, call.arguments) == ("modify_channel", (9,))


def test_a_direct_message_has_no_server() -> None:
    home = models.Guild(id=models.Snowflake(20))

    for part in ({"guild": home}, {"roles": [role(1, 1)]}):
        with pytest.raises(ValueError, match="guild_id=None is a direct"):
            testing.FakeContext(guild_id=None, **part)
