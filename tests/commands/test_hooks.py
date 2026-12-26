"""Hooks run around commands, and checks say no."""

import asyncio
from collections.abc import AsyncGenerator, Hashable
import re
import time
from typing import override

import pytest

import fake_discord
from phobos import commands
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import restful

Permissions = permissions.Permissions


class PlainContext(interactions.Context):
    """Keeps what a person reads. It has no Discord behind it."""

    def __init__(
        self,
        user: int = 1,
        guild: int | None = 2,
        channel: int = 3,
        allowed: Permissions = Permissions.SEND_MESSAGES,
    ) -> None:
        super().__init__(
            user=models.User(id=models.Snowflake(user)),
            guild_id=None if guild is None else models.Snowflake(guild),
            channel_id=models.Snowflake(channel),
        )
        self.allowed = allowed
        self.read: list[str] = []

    @override
    async def send(self, message: layouts.Message, *, private: bool) -> None:
        self.read.append(message.content)

    @override
    async def change(self, message: layouts.Message) -> None: ...

    @override
    async def fetch_permissions(self) -> permissions.Permissions:
        return self.allowed


class NoCalls:
    """Sends nothing, because these tests use their own context."""

    async def create_answer(self, *args, **more) -> None: ...

    async def edit_answer(self, *args, **more) -> None: ...

    async def delete_answer(self, *args, **more) -> None: ...

    async def send_follow_up(self, *args, **more) -> None: ...


def shop(**settings) -> commands.CommandRegistry:
    """Returns a registry with one command, `/buy`."""
    registry = commands.CommandRegistry(NoCalls())

    @registry.command(**settings)
    async def buy(context: interactions.Context) -> None:
        """Buy something."""
        await context.respond("Thanks")

    return registry


async def use(registry, context=None, *words: str) -> list[str]:
    """Runs a command, and returns what the person reads."""
    context = PlainContext() if context is None else context
    found = registry.find(words or ("buy",))
    assert found is not None
    await registry.run(found, context, {})
    answers = context.read.copy()
    context.read.clear()
    return answers


# The order.


def layer(name: str, log: list[str]) -> hooks.Hook:
    """Returns a hook that writes down when it runs."""

    @hooks.hook
    async def write(context: interactions.Context) -> AsyncGenerator[None]:
        log.append(f"+{name}")
        try:
            yield
        finally:
            log.append(f"-{name}")

    return write


def onion(log: list[str], *, fails: bool) -> commands.CommandRegistry:
    """Returns a registry with a hook and a check at every level."""

    def check(name: str) -> hooks.Check:
        async def write(context: interactions.Context) -> None:
            log.append(f"?{name}")

        return write

    group = commands.Group(
        "a", "A", hooks=[layer("group", log)], checks=[check("group")]
    )
    inner = commands.Group(
        "b", "B", hooks=[layer("inner", log)], checks=[check("inner")]
    )
    group.add(inner)

    @inner.command(
        hooks=[layer("command", log), layer("last", log)],
        checks=[check("command")],
    )
    async def c(context: interactions.Context) -> None:
        """Do it."""
        log.append("run")
        if fails:
            raise LookupError

    registry = commands.CommandRegistry(
        NoCalls(), hooks=[layer("bot", log)], checks=[check("bot")]
    )
    registry.add(group, hooks=[layer("plugin", log)], checks=[check("plugin")])
    return registry


@pytest.mark.parametrize("fails", [False, True])
async def test_hooks_run_from_bot_to_command_and_leave_in_reverse(
    fails,
) -> None:
    log: list[str] = []

    await use(onion(log, fails=fails), None, "a", "b", "c")

    names = ["bot", "plugin", "group", "inner", "command"]
    assert log == [
        *(f"+{name}" for name in names),
        "+last",
        *(f"?{name}" for name in names),
        "run",
        "-last",
        *(f"-{name}" for name in reversed(names)),
    ]


async def test_a_hook_can_refuse_and_the_outer_ones_still_leave() -> None:
    log: list[str] = []

    @hooks.hook
    async def closed(context: interactions.Context) -> AsyncGenerator[None]:
        raise errors.CheckFailedError("The shop opens at 8.")
        yield

    inner = layer("inner", log)
    registry = shop(hooks=[layer("outer", log), closed, inner])

    assert await use(registry) == ["The shop opens at 8."]
    assert log == ["+outer", "-outer"]


async def test_a_hook_sees_the_error_but_cannot_hide_it(caplog) -> None:
    seen: list[Exception] = []

    @hooks.hook
    async def hide(context: interactions.Context) -> AsyncGenerator[None]:
        try:
            yield
        except LookupError as error:
            seen.append(error)

    registry = commands.CommandRegistry(NoCalls(), hooks=[hide])

    @registry.command()
    async def buy(context: interactions.Context) -> None:
        """Buy something."""
        raise LookupError

    assert await use(registry) == ["Something went wrong."]
    assert len(seen) == 1
    assert "/buy failed" in caplog.text


async def test_a_hook_that_fails_afterwards_is_logged(caplog) -> None:
    @hooks.hook
    async def broken(context: interactions.Context) -> AsyncGenerator[None]:
        yield
        raise LookupError

    registry = shop(hooks=[broken])

    assert await use(registry) == ["Thanks", "Something went wrong."]
    assert "/buy failed" in caplog.text


async def test_hooks_leave_when_the_command_is_cancelled() -> None:
    log: list[str] = []
    started = asyncio.Event()
    limit = hooks.Limit(1)
    registry = commands.CommandRegistry(NoCalls())

    @registry.command(hooks=[layer("hook", log), limit])
    async def buy(context: interactions.Context) -> None:
        """Buy something."""
        started.set()
        await asyncio.sleep(60)

    task = asyncio.create_task(use(registry))
    async with asyncio.timeout(5):
        await started.wait()
    assert await use(registry) == ["This is still running. Please wait."]
    log.clear()
    task.cancel()
    await asyncio.wait([task])

    assert task.cancelled()
    assert log == ["-hook"]
    async with limit(PlainContext()):
        pass  # Its place is free again.


# Limits.


async def test_limit_frees_its_place_after_an_error() -> None:
    limit = hooks.Limit(1)
    registry = commands.CommandRegistry(NoCalls())

    @registry.command(hooks=[limit])
    async def buy(context: interactions.Context) -> None:
        """Buy something."""
        raise LookupError

    async def refuse(context: interactions.Context) -> None:
        raise errors.CheckFailedError("No.")

    @registry.command(hooks=[limit], checks=[refuse])
    async def sell(context: interactions.Context) -> None:
        """Sell something."""

    for _ in range(3):
        assert await use(registry) == ["Something went wrong."]
        assert await use(registry, None, "sell") == ["No."]


async def test_limit_counts_runs_at_the_same_time() -> None:
    limit = hooks.Limit(2, by=hooks.by_server)

    async with limit(PlainContext(user=1)):
        async with limit(PlainContext(user=2)):
            with pytest.raises(errors.CheckFailedError, match="still running"):
                async with limit(PlainContext(user=3)):
                    pass
            async with limit(PlainContext(guild=9)):
                pass
        async with limit(PlainContext(user=3)):
            pass


@pytest.fixture
def clock(monkeypatch) -> list[float]:
    """Stops the time. The test moves it on."""
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    return now


async def allows(check: hooks.Check, **place) -> bool:
    try:
        await check(PlainContext(**place))
    except errors.CheckFailedError:
        return False
    return True


@pytest.mark.parametrize(
    ("by", "together", "apart"),
    [
        (hooks.by_user, {"guild": 8, "channel": 9}, {"user": 7}),
        (hooks.by_server, {"user": 7, "channel": 9}, {"guild": 8}),
        (hooks.by_channel, {"user": 7}, {"channel": 9}),
    ],
)
async def test_cooldown_counts_per_person_server_or_channel(
    by, together, apart
) -> None:
    cooldown = hooks.Cooldown(1, seconds=60, by=by)

    assert await allows(cooldown)
    assert not await allows(cooldown, **together)
    assert await allows(cooldown, **apart)


async def test_cooldown_can_count_everyone_or_in_your_own_way() -> None:
    def by_half(context: interactions.Context) -> Hashable:
        return context.user.id % 2

    for by, last in ((hooks.everyone, False), (by_half, True)):
        cooldown = hooks.Cooldown(1, seconds=60, by=by)
        assert await allows(cooldown, user=1)
        assert not await allows(cooldown, user=3, guild=8, channel=9)
        assert await allows(cooldown, user=4, guild=8, channel=9) is last


async def test_two_direct_messages_do_not_share_a_server() -> None:
    cooldown = hooks.Cooldown(1, seconds=60, by=hooks.by_server)

    assert await allows(cooldown, guild=None, channel=1)
    assert await allows(cooldown, guild=None, channel=2)
    assert not await allows(cooldown, guild=None, channel=1)


async def test_cooldown_says_how_long_and_then_ends(clock) -> None:
    registry = shop(checks=[hooks.Cooldown(2, seconds=60)])

    assert await use(registry) == ["Thanks"]
    clock[0] += 18
    assert await use(registry) == ["Thanks"]
    assert await use(registry) == ["Try again in 42 seconds."]
    clock[0] += 41.5
    assert await use(registry) == ["Try again in 1 second."]
    # A refused try does not count, so this is the first one's end.
    clock[0] += 0.5
    assert await use(registry) == ["Thanks"]
    assert await use(registry) == ["Try again in 18 seconds."]


async def test_two_commands_can_share_one_cooldown() -> None:
    cooldown = hooks.Cooldown(1, seconds=60)
    registry = shop(checks=[cooldown])

    @registry.command(checks=[cooldown])
    async def sell(context: interactions.Context) -> None:
        """Sell something."""

    assert await use(registry) == ["Thanks"]
    assert await use(registry, None, "sell") == ["Try again in 60 seconds."]


async def test_cooldowns_and_limits_forget_people(clock) -> None:
    cooldown = hooks.Cooldown(2, seconds=60)
    limit = hooks.Limit(1)

    for user in range(1000):
        assert await allows(cooldown, user=user)
        async with limit(PlainContext(user=user)):
            pass
        clock[0] += 1

    # Only those of the last minute are still there.
    assert len(cooldown._used) == 60
    assert not limit._running


async def test_someone_who_never_stops_keeps_nobody_in_the_memory(
    clock,
) -> None:
    cooldown = hooks.Cooldown(9, seconds=60)

    for user in range(1, 1000):
        assert await allows(cooldown, user=user)
        await allows(cooldown, user=0)
        clock[0] += 1

    assert len(cooldown._used) == 61


async def slow_key(context) -> int:
    """Every coroutine is another object, so nobody would ever wait."""
    return context.user.id


class SlowKey:
    async def __call__(self, context) -> int:
        return context.user.id


def many_keys(context):
    yield context.user.id


async def slow_keys(context):
    yield context.user.id


@pytest.mark.parametrize(
    ("by", "text"),
    [
        (slow_key, "'slow_key' cannot be by, because it has async or yield"),
        (SlowKey(), "SlowKey.* cannot be by"),
        (many_keys, "'many_keys' cannot be by"),
        (slow_keys, "'slow_keys' cannot be by"),
        (5, "5 cannot be by"),
        (lambda: 1, "cannot be by, because it takes too few values"),
        (lambda context, level: 1, "because it asks for 'level'"),
        (lambda context, level: 1, f"It is in {re.escape(__file__)}, line"),
    ],
)
def test_who_counts_together_must_be_a_function_that_works(by, text) -> None:
    with pytest.raises(errors.CommandError, match=f"Cooldown: .*{text}"):
        hooks.Cooldown(1, seconds=60, by=by)
    with pytest.raises(errors.CommandError, match=f"Limit: .*{text}"):
        hooks.Limit(1, by=by)


@pytest.mark.parametrize(
    "make",
    [
        lambda: hooks.Cooldown(0, seconds=60),
        lambda: hooks.Cooldown(1, seconds=0),
        lambda: hooks.Limit(0),
        lambda: hooks.Needs(Permissions(0)),
    ],
)
def test_settings_that_make_no_sense_raise(make) -> None:
    with pytest.raises(ValueError):
        make()


# Permissions.


async def test_guild_only_refuses_direct_messages() -> None:
    registry = shop(checks=[hooks.guild_only])

    assert await use(registry) == ["Thanks"]
    assert await use(registry, PlainContext(guild=None)) == [
        "This only works in a server."
    ]


async def test_needs_names_what_is_missing() -> None:
    both = Permissions.BAN_MEMBERS | Permissions.KICK_MEMBERS
    registry = shop(checks=[hooks.Needs(both)])

    for allowed, text in (
        (both, "Thanks"),
        (both | Permissions.SEND_MESSAGES, "Thanks"),
        (
            Permissions.KICK_MEMBERS,
            "You need these permissions: Ban Members.",
        ),
        (
            Permissions(0),
            "You need these permissions: Kick Members, Ban Members.",
        ),
    ):
        assert await use(registry, PlainContext(allowed=allowed)) == [text]
    assert await use(registry, PlainContext(guild=None, allowed=both)) == [
        "This only works in a server."
    ]


@pytest.mark.parametrize(
    ("allowed", "text"),
    [
        (Permissions.BAN_MEMBERS, "Thanks"),
        (Permissions.ADMINISTRATOR, "Thanks"),
        (
            Permissions.SEND_MESSAGES,
            "You need these permissions: Ban Members.",
        ),
    ],
)
async def test_needs_reads_the_interaction_and_lets_administrators_pass(
    allowed, text
) -> None:
    async with (
        fake_discord.FakeREST() as discord,
        restful.RESTClient("fake-token", url=discord.url) as rest,
    ):
        registry = commands.CommandRegistry(
            rest, checks=[hooks.Needs(Permissions.BAN_MEMBERS)]
        )

        @registry.command()
        async def buy(context: interactions.Context) -> None:
            """Buy something."""
            await context.respond("Thanks")

        await rest.set_commands(9, registry.payload())
        ada = fake_discord.FakePerson(discord, permissions=int(allowed))
        event = models.encode(ada.use("buy"))
        await registry.handle(events.decode("INTERACTION_CREATE", event))

        assert ada.answer["message"]["content"] == text
        # One call uploaded the commands, and one answered.
        assert len(discord.calls) == 2


# Mistakes.


class Door:
    """Something with a guard that is a method, and one that is a list."""

    keys = ()

    def is_open(self) -> bool: ...


def test_a_misspelt_guard_is_refused() -> None:
    class Method(Door):
        def is_opn(self) -> bool: ...

    class Attribute(Door):
        key = ("gold",)

    for door, text in ((Method(), "is_open"), (Attribute(), "keys")):
        with pytest.raises(errors.CommandError) as caught:
            hooks.check_spelling("Door", door, guards=("is_open", "keys"))
        assert f"Did you mean {text}?" in str(caught.value)


def test_a_method_cannot_be_a_misspelt_list() -> None:
    class Fine(Door):
        is_opn = ("a list",)
        size = 5

        def key(self) -> None: ...
        def close(self) -> None: ...

    hooks.check_spelling("Fine", Fine(), guards=("is_open", "keys"))


class Shop:
    """Has hooks that are methods, and counts how often they run."""

    def __init__(self) -> None:
        self.log: list[str] = []

    @hooks.hook
    async def around(self, context):
        self.log.append("method")
        yield

    @hooks.hook
    async def __call__(self, context):
        self.log.append("call")
        yield

    @hooks.hook
    async def lonely(self):
        yield


async def test_a_hook_can_be_a_method() -> None:
    owner = Shop()
    registry = shop(hooks=[owner.around, owner])

    assert await use(registry) == ["Thanks"]
    assert owner.log == ["method", "call"]


@pytest.mark.parametrize(
    ("hook", "text"),
    [
        (Shop().lonely, "lonely cannot be a hook, because it takes too few"),
        (Shop.around, "around cannot be a hook, because it is a method, and"),
    ],
)
def test_a_method_that_is_no_hook_is_refused_when_it_is_added(
    hook, text
) -> None:
    with pytest.raises(errors.CommandError, match=text):
        shop(hooks=[hook])


def test_a_hook_needs_async_and_a_yield() -> None:
    def no_async(context):
        yield

    async def no_yield(context): ...

    for function in (no_async, no_yield):
        with pytest.raises(
            errors.CommandError, match=f"{function.__name__} cannot be a hook"
        ):
            hooks.hook(function)
