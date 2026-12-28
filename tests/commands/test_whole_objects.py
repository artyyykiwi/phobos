"""A command gets a whole person, channel or role, and not only its ID."""

from collections.abc import AsyncIterator
from typing import Annotated, override

import pytest

from commands import stages
from phobos import commands
from phobos import errors
from phobos import interactions
from phobos import models
from phobos import options
from phobos import permissions
from phobos import testing

P = permissions.Permissions
Kind = models.ChannelType
TEXT, VOICE, PRIVATE_THREAD = 0, 2, 12
HIDDEN = "`where` must be a channel of this server that you can see. "


@pytest.fixture
async def stage() -> AsyncIterator[stages.Stage]:
    async with stages.open_stage() as stage:
        yield stage


@commands.command()
async def show(
    context: interactions.Context,
    who: models.User | None = None,
    where: models.Channel | None = None,
    what: models.Role | None = None,
) -> None:
    """Show something."""
    assert who is None or type(who) is models.User
    assert where is None or where.guild_id == context.guild_id
    names = [who and who.username, where and where.name, what and what.name]
    await context.respond(" ".join(map(str, names)))


class Show(commands.Command):
    name = "show"
    description = "Show something"
    who = commands.whole_user("Who", default=None)
    where = commands.whole_channel("Where", default=None)
    what = commands.whole_role("What", default=None)

    @override
    async def run(self, context: interactions.Context) -> None:
        who = self.who and self.who.username
        where = self.where and self.where.name
        what = self.what and self.what.name
        await context.respond(f"{who} {where} {what}")


STYLES = [show, Show()]


@pytest.mark.parametrize("command", STYLES)
async def test_a_slash_command_gets_them_without_a_call(
    stage, command
) -> None:
    stage.registry.add(command)
    stage.discord.add_channel(6)
    stage.discord.add_role(7)
    ada = stage.ada

    assert await stage.use(ada, "show", who="8") == "person8 None None"
    assert await stage.use(ada, "show", where="6") == "None a None"
    assert await stage.use(ada, "show", what="7") == "None None role7"
    assert await stage.use(ada, "show") == "None None None"
    # Somebody who is not in the server is still a person.
    assert await stage.use(stage.stranger, "show", who="8") == (
        "person8 None None"
    )
    assert stage.questions() == []


async def test_they_can_act_like_all_others(stage) -> None:
    @stage.registry.command()
    async def close(
        context: interactions.Context, role: models.Role, room: models.Channel
    ) -> None:
        """Close a role."""
        assert room.permissions == P.VIEW_CHANNEL
        await role.delete()
        await context.respond("Gone")

    # Nobody taught the fake Discord to delete a role.
    await stage.use(stage.ada, "close", role="7", room="6")

    deleted = [
        call.path for call in stage.discord.calls if call.method == "DELETE"
    ]
    assert deleted == [f"/guilds/{stages.SERVER}/roles/7"]


@pytest.mark.parametrize("name", ["who", "where", "what"])
async def test_a_missing_object_is_a_refusal_and_no_crash(
    stage, caplog, name
) -> None:
    ran: list[str] = []

    @stage.registry.command()
    async def look(
        context: interactions.Context,
        who: models.User | None = None,
        where: models.Channel | None = None,
        what: models.Role | None = None,
    ) -> None:
        """Look."""
        ran.append(name)

    await stage.upload()
    wanted = {"who": "a person", "where": "a channel", "what": "a role"}
    for resolved in ({}, {"roles": {"1": {"id": "1", "name": "x"}}}):
        raw = stage.ada.use("look", **{name: "7"})
        raw["data"]["resolved"] = resolved
        assert await stage.send(stage.ada, raw) == (
            f"`{name}` must be {wanted[name]}."
        )
    assert ran == []
    # The upload is right, so nobody has to do anything.
    assert caplog.records == []


async def test_another_type_than_uploaded_is_an_old_command(
    stage, caplog
) -> None:
    stage.registry.add(show)
    await stage.upload()
    raw = stage.ada.use("show", what="7")
    (option,) = raw["data"]["options"]
    option |= {"type": 3, "value": "7"}
    raw["data"]["resolved"] = {}

    assert await stage.send(stage.ada, raw) == "`what` must be a role."
    assert "Discord has another form of /show" in caplog.text


class PictureOption(
    options.Option[models.Attachment], frozen=True, kw_only=True
):
    """An option of somebody else, from the time before `WholeOption`."""

    kind = models.OptionType.ATTACHMENT
    wanted = "a picture"

    @override
    def from_json(self, value: object) -> models.Attachment:
        if not isinstance(
            value, models.Attachment
        ) or not value.filename.endswith(".png"):
            raise ValueError
        return value


class Look(commands.Command):
    name = "look"
    description = "Look at a picture"
    picture = PictureOption()
    note = commands.string("Why", default="")

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond(self.picture.filename)


async def test_an_option_of_your_own_gets_the_file(stage, caplog) -> None:
    stage.registry.add(Look())
    await stage.upload()
    refusal = "`picture` must be a picture."

    for name, answer in (("cat.png", "cat.png"), ("cat.txt", refusal)):
        file = {"id": "14", "size": 1, "filename": name}
        raw = stage.ada.use("look", picture="14")
        raw["data"]["resolved"]["attachments"]["14"] = file
        assert await stage.send(stage.ada, raw) == answer
        (chat,) = await stage.say(stage.ada, "!look", attachments=[file])
        assert chat.startswith(answer)
    raw = stage.ada.use("look", picture="14")
    raw["data"]["resolved"] = {}
    assert await stage.send(stage.ada, raw) == refusal
    # Discord knows nothing about pictures, so the upload is right.
    assert caplog.records == []


# Chat, where people can write any number.


@pytest.mark.parametrize("command", STYLES)
async def test_in_chat_the_bot_asks_for_what_it_must_know(
    stage, command
) -> None:
    stage.registry.add(command)
    discord, ada = stage.discord, stage.ada
    discord.people[8] = {"id": "8", "username": "eve"}
    discord.add_channel(6)
    discord.permissions[6, ada.id] = int(P.VIEW_CHANNEL)
    discord.add_role(7)

    assert await stage.say(ada, "!show 8 <#6> <@&7>") == ["eve a role7"]
    assert stage.questions() == [
        "/users/8",
        "/channels/6",
        f"/channels/6/permissions/member/{ada.id}",
        f"/guilds/{stages.SERVER}/roles/7",
    ]
    discord.calls.clear()
    # For a mention, Discord has sent the person already.
    mentions = [
        {"id": "9", "username": "bob", "member": {"roles": []}},
    ]
    assert await stage.say(ada, "!show <@9>", mentions=mentions) == [
        "bob None None"
    ]
    assert stage.questions() == []


async def test_nobody_can_name_a_channel_that_they_cannot_see(stage) -> None:
    ran: list[models.Channel] = []
    text = Annotated[
        models.Channel, commands.whole_channel(channel_types=[Kind.GUILD_TEXT])
    ]

    @stage.registry.command()
    async def look(
        context: interactions.Context, where: models.Channel
    ) -> None:
        """Look into a channel."""
        ran.append(where)

    @stage.registry.command()
    async def read(context: interactions.Context, where: text) -> None:
        """Read a channel."""
        ran.append(where)

    @stage.registry.command()
    async def peek(
        context: interactions.Context,
        where: Annotated[
            commands.ChannelId,
            commands.channel(channel_types=[Kind.GUILD_TEXT]),
        ],
    ) -> None:
        """Take the ID only."""

    discord, ada = stage.discord, stage.ada
    see = int(P.VIEW_CHANNEL)

    def open_channel(number: int, allowed: int | None, **more) -> None:
        discord.add_channel(number, **more)
        if allowed is not None:
            discord.permissions[number, ada.id] = allowed

    open_channel(90, see, guild_id=21)  # Another server of the bot.
    open_channel(91, 0)  # Hidden from her.
    open_channel(92, None)  # Discord does not know her there.
    open_channel(93, see, guild_id=None)  # Messages of somebody else.
    open_channel(94, see, kind=PRIVATE_THREAD)  # Not invited.
    open_channel(95, 0, kind=VOICE)  # Hidden, and of another kind.
    for name in ("look", "read", "peek"):
        for number in (90, 91, 92, 93, 94, 95, 96):  # There is no 96.
            for written in (f"{number}", f"<#{number}>"):
                assert await stage.say(ada, f"!{name} {written}") == [
                    f"{HIDDEN}Usage: `!{name} <where>`"
                ]
    # Nor in a direct message, not even this one.
    for number in (6, stage.stranger.channel_id):
        assert await stage.say(stage.stranger, f"!look {number}") == [
            f"{HIDDEN}Usage: `!look <where>`"
        ]
    assert ran == []


async def test_a_channel_in_chat_says_what_the_person_may_do(stage) -> None:
    seen: list[models.Channel] = []

    @stage.registry.command()
    async def look(
        context: interactions.Context, where: models.Channel
    ) -> None:
        """Look into a channel."""
        seen.append(where)

    discord = stage.discord
    # Whoever writes in a thread sees it, also without an invitation.
    discord.add_channel(stages.HERE, kind=PRIVATE_THREAD)
    discord.add_channel(6, kind=PRIVATE_THREAD)
    allowed = P.VIEW_CHANNEL | P.MANAGE_THREADS
    discord.permissions[6, stage.ada.id] = int(allowed)

    assert await stage.say(stage.ada, f"!look {stages.HERE}") == []
    assert await stage.say(stage.ada, "!look 6") == []
    assert [each.id for each in seen] == [stages.HERE, 6]
    assert [each.permissions for each in seen] == [P(0), allowed]


async def test_a_role_is_only_from_this_server(stage) -> None:
    ran: list[models.Role] = []

    @stage.registry.command()
    async def give(context: interactions.Context, what: models.Role) -> None:
        """Give a role."""
        ran.append(what)
        await what.delete()

    stage.discord.add_role(7)
    stage.discord.add_role(8, guild_id=21)
    refusal = "`what` must be a role of this server. Usage: `!give <what>`"

    assert await stage.say(stage.ada, "!give 8") == [refusal]
    assert await stage.say(stage.ada, "!give 9") == [refusal]
    stage.discord.calls.clear()
    assert await stage.say(stage.stranger, "!give 7") == [refusal]
    assert stage.questions() == []
    assert ran == []

    await stage.say(stage.ada, "!give 7")
    assert [role.name for role in ran] == ["role7"]
    assert stage.discord.calls[-2].path == f"/guilds/{stages.SERVER}/roles/7"


@pytest.mark.parametrize(
    ("written", "answer"),
    [
        ("99", "`who` must be a person."),  # Nobody has this ID.
        ("eve", "`who` must be a person."),
        ("<@&7>", "`who` must be a person."),
    ],
)
async def test_a_person_must_exist(stage, written, answer) -> None:
    @stage.registry.command()
    async def greet(context: interactions.Context, who: models.User) -> None:
        """Greet somebody."""
        await context.respond("Hi")

    assert await stage.say(stage.ada, f"!greet {written}") == [
        f"{answer} Usage: `!greet <who>`"
    ]


class OldCalls:
    """What somebody wrote for an older version, without the new calls."""

    def __init__(self) -> None:
        self.sent: list[str] = []

    async def send(self, channel_id, message, *, reply_to=None) -> None:
        self.sent.append(message.content)

    async def edit_message(self, channel_id, message_id, message): ...
    async def show_typing(self, channel_id): ...
    async def open_direct_message(self, user_id): ...

    async def get_channel(self, channel_id):
        return models.Channel(
            id=models.Snowflake(channel_id),
            guild_id=models.Snowflake(stages.SERVER),
        )

    async def fetch_permissions(self, channel_id, user_id):
        return P.VIEW_CHANNEL


async def test_calls_of_your_own_work_as_long_as_nobody_needs_more(
    stage, caplog
) -> None:
    rest = OldCalls()
    stage.rest = rest

    @stage.registry.command()
    async def old(
        context: interactions.Context,
        who: commands.UserId,
        where: commands.ChannelId,
        what: commands.RoleId,
        room: models.Channel,
    ) -> None:
        """Use only the old types."""
        await context.respond(f"{who} {where} {what} {room.id}")

    stage.registry.add(show)
    await stage.say(stage.ada, "!old 1 2 3 4")
    assert rest.sent == ["1 2 3 4"]
    await stage.say(stage.ada, "!show 8")
    assert rest.sent[1:] == ["Something went wrong."]
    assert "no attribute 'get_user'" in caplog.text


# Tests of your own bot.


async def test_a_test_gives_and_finds_whole_objects() -> None:
    (answer,) = await testing.run(
        show,
        who=models.User(id=models.Snowflake(1), username="eve"),
        what=models.Role(id=models.Snowflake(2), name="mods"),
    )
    assert answer.content == "eve None mods"
    assert await testing.say("!show <@5> <#6> <@&7>", show) == [
        "person5 channel6 role7"
    ]
    assert await testing.say("!show 5", Show()) == ["person5 None None"]
    with pytest.raises(errors.BadValueError, match="`who` must be a person"):
        await testing.run(show, who=5)


# Right clicks.


class Roles(commands.MemberCommand):
    name = "Roles"

    @override
    async def run(
        self, context: interactions.Context, target: models.Member, /
    ) -> None:
        assert target.user is not None
        await context.respond(f"{target.user.username} {target.roles}")


@pytest.mark.parametrize("is_class", [False, True])
async def test_a_right_click_can_ask_for_the_member(
    stage, caplog, is_class
) -> None:
    if is_class:
        stage.registry.add(Roles())
    else:

        @stage.registry.user_command("Roles")
        async def roles(
            context: interactions.Context, who: models.Member
        ) -> None:
            await Roles().run(context, who)

        assert isinstance(roles, commands.FunctionMemberCommand)
    await stage.upload()
    eve = {"id": "7", "username": "eve"}
    member = {"roles": ["5"], "joined_at": None}

    raw = stage.ada.right_click("Roles", 2, eve, member=member)
    assert await stage.send(stage.ada, raw) == "eve (5,)"
    # Somebody left, but their messages are still there.
    raw = stage.ada.right_click("Roles", 2, eve)
    refusal = "This only works in a server, and only on its members."
    assert await stage.send(stage.ada, raw) == refusal
    raw = stage.stranger.right_click("Roles", 2, eve)
    assert await stage.send(stage.stranger, raw) == refusal
    assert caplog.records == []


async def test_the_type_of_the_person_decides(stage) -> None:
    async def user(context: interactions.Context, who: models.User): ...
    async def both(
        context: interactions.Context, who: models.User | models.Member
    ): ...
    async def untyped(context, who): ...
    async def member(context, who: models.Member | None): ...
    async def role(context, who: models.Role): ...
    async def alone(context): ...

    for function in (user, both, untyped):
        made = commands.user_command("X")(function)
        assert type(made) is commands.FunctionUserCommand
    made = commands.user_command("X")(member)
    assert type(made) is commands.FunctionMemberCommand
    with pytest.raises(errors.SignatureError, match=r"role gets User.*Role"):
        commands.user_command("X")(role)
    with pytest.raises(errors.SignatureError, match="2 parameters"):
        commands.user_command("X")(alone)
    with pytest.raises(errors.CommandError, match="brackets"):
        stage.registry.user_command(user)
