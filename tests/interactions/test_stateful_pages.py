"""Pages that know what they are about, also after a restart."""

from collections.abc import AsyncIterator
from typing import Any, override

import pytest

from interactions import clicks
from phobos import components
from phobos import errors
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions

Context = interactions.Context
OLD = ("This button is out of date.", True)
ADA = 1234567890123456789


class Query(models.Model, frozen=True, kw_only=True):
    word: str
    maker_id: models.Snowflake | None = None


CAT = Query(word="cat")


class Search(components.StatefulPages[Query]):
    name = "search"
    state_type = Query

    @override
    async def count(self, state: Query) -> int:
        return len(state.word)

    @override
    async def show(self, state: Query, number: int) -> str:
        return f"{state.word} {state.word[number]}"


async def open_pages(rest, person, pages, state) -> dict:
    """Opens pages with a slash command, and returns the message."""
    context = interactions.InteractionContext(
        clicks.read(person.use("open")), rest
    )
    await pages.open(context, state)
    return person.answer["message"]


async def turn(registry, person, label: str) -> str:
    """Turns the page of the last answer, and returns the new text."""
    message = person.answer["message"]
    await clicks.press(registry, person, label, message)
    return person.answer["message"]["content"]


def grey(person) -> list[bool]:
    """Returns whether "Back" and "Next" are grey."""
    (row,) = person.answer["message"]["components"]
    return [one.get("disabled", False) for one in row["components"]]


async def test_every_page_gets_the_state(rest, registry, ada) -> None:
    registry.add(Search())
    message = await open_pages(rest, ada, Search(), CAT)

    seen = [(message["content"], grey(ada))]
    for label in ("Next", "Next", "Back"):
        seen.append((await turn(registry, ada, label), grey(ada)))

    assert seen == [
        ("cat c", [True, False]),
        ("cat a", [False, False]),
        ("cat t", [False, True]),
        ("cat a", [False, False]),
    ]


async def test_two_people_read_about_different_things(
    rest, registry, ada, bob
) -> None:
    """Also with the object that everybody shares."""
    search = Search()
    registry.add(search)
    await open_pages(rest, ada, search, CAT)
    await open_pages(rest, bob, search, Query(word="dog"))

    assert await turn(registry, ada, "Next") == "cat a"
    assert await turn(registry, bob, "Next") == "dog o"
    assert vars(search) == {}


async def test_the_pages_turn_in_a_new_bot(rest, ada) -> None:
    await open_pages(rest, ada, Search(), CAT)

    other_bot = components.ComponentRegistry(rest)
    other_bot.add(Search())

    assert await turn(other_bot, ada, "Next") == "cat a"


NEXT = "search~JL2WKZMBzxEiEPR96YEVxApNC8nHksCjY2F0"


async def test_the_form_of_the_buttons_is_a_promise(
    discord, rest, registry, ada
) -> None:
    # Old messages hold exactly this. If this test fails, their pages do
    # not turn any more after an update of Phobos.
    ada.id = ADA
    registry.add(Search())
    message = await open_pages(rest, ada, Search(), CAT)

    button = message["components"][0]["components"][1]
    assert button["custom_id"] == NEXT


async def test_only_who_opened_them_turns_the_pages(
    discord, rest, registry, ada, bob
) -> None:
    class Open(Search):
        name = "open-search"
        for_everyone = True

        @override
        async def show(self, state: Query, number: int) -> str:
            return f"{self.opener_id == ada.id} {number}"

    registry.add(Search())
    registry.add(Open())
    message = await open_pages(rest, ada, Search(), CAT)
    await clicks.press(registry, bob, "Next", message)
    message = await open_pages(rest, ada, Open(), CAT)
    await clicks.press(registry, bob, "Next", message)

    text = "Only the person who opened this can turn the pages."
    assert clicks.shown(discord) == [(text, True)]
    assert bob.answer["message"]["content"] == "True 1"


async def test_checks_and_hooks_run_around_every_page(
    discord, rest, registry, ada
) -> None:
    order: list[str] = []

    @hooks.hook
    async def around(context: Context) -> AsyncIterator[None]:
        order.append("in")
        yield
        order.append("out")

    async def refuse(context: Context) -> None:
        raise errors.CheckFailedError("Not today.")

    class Loud(Search):
        hooks = (around,)

    class Closed(Search):
        name = "closed"
        checks = (refuse,)

    registry.add(Loud())
    await open_pages(rest, ada, Loud(), CAT)
    await turn(registry, ada, "Next")
    with pytest.raises(errors.CheckFailedError):
        await open_pages(rest, ada, Closed(), CAT)

    assert order == ["in", "out"] * 2


class Plain(components.Pages):
    """Pages without a state, only for some people."""

    name = "plain"
    needs = permissions.Permissions.BAN_MEMBERS

    @override
    async def count(self) -> int:
        return 2

    @override
    async def show(self, number: int) -> str:
        return f"plain {number}"


async def test_needs_guards_the_first_page_and_every_later_one(
    discord, rest, registry, ada
) -> None:
    class Secret(Search):
        name = "secret"
        needs = permissions.Permissions.BAN_MEMBERS

    async def open_plain() -> None:
        event = clicks.read(ada.use("open"))
        await Plain().open(interactions.InteractionContext(event, rest))

    async def open_secret() -> None:
        await open_pages(rest, ada, Secret(), CAT)

    registry.add(Secret())
    registry.add(Plain())
    refusal = "You need these permissions: Ban Members."
    for open_them in (open_plain, open_secret):
        ada.permissions = int(permissions.Permissions.BAN_MEMBERS)
        await open_them()
        message = ada.answer["message"]
        ada.permissions = 0
        with pytest.raises(errors.CheckFailedError, match=refusal):
            await open_them()
        await clicks.press(registry, ada, "Next", message)

    assert clicks.shown(discord) == [(refusal, True)] * 2


async def test_nothing_to_show_is_a_refusal(rest, ada) -> None:
    with pytest.raises(errors.CheckFailedError, match="There is nothing to"):
        await open_pages(rest, ada, Search(), Query(word=""))

    assert ada.tokens[-1] not in ada._discord.answers


async def test_pages_can_have_nothing_to_carry(rest, registry, ada) -> None:
    class Rules(components.StatefulPages[components.Empty]):
        name = "rules"

        @override
        async def count(self, state: components.Empty) -> int:
            return 2

        @override
        async def show(
            self, state: components.Empty, number: int
        ) -> layouts.Message:
            return layouts.Message(content=f"Rule {number}")

    registry.add(Rules())
    await open_pages(rest, ada, Rules(), components.Empty())

    assert await turn(registry, ada, "Next") == "Rule 1"


# What does not fit.


async def test_a_state_that_is_too_large_fails_before_anything_is_sent(
    discord, rest, ada
) -> None:
    ran = []

    class Watched(Search):
        async def note(self) -> None:
            ran.append("ran")

        @override
        async def count(self, state: Query) -> int:
            ran.append("counted")
            return 1

    with pytest.raises(errors.PayloadTooLargeError) as caught:
        await open_pages(rest, ada, Watched(), Query(word="a" * 60))

    text = str(caught.value)
    assert text.startswith("The button 'search' has a custom_id of 1")
    assert "but Discord allows 100. The name takes 6 of them, and the " in text
    assert "Query, the number of the page and its opener " in text
    assert ran == []
    assert ada.tokens[-1] not in discord.answers


async def test_a_state_that_opens_can_also_be_turned_to_the_last_page(
    rest, registry, ada
) -> None:
    """The number of a page takes one, two or three bytes."""

    class Long(Search):
        @override
        async def count(self, state: Query) -> int:
            return 65_000

        @override
        async def show(self, state: Query, number: int) -> str:
            return str(number)

    pages = Long()
    registry.add(pages)
    longest = 0
    for length in range(30, 60):
        try:
            await open_pages(rest, ada, pages, Query(word="a" * length))
        except errors.PayloadTooLargeError:
            break
        longest = length
        message = ada.answer["message"]
        place = pages_at(64_998, ada, length)
        await registry.handle(clicks.read(ada.click(place, message)))
        assert ada.answer["message"]["content"] == "64998"
        assert await turn(registry, ada, "Next") == "64999"

    assert longest == 48  # With the name `search`, as the guide says.


def pages_at(number: int, person, length: int) -> str:
    """Returns the text of a button that leads to a page."""
    search = Search()
    search.opener_id = models.Snowflake(person.id)
    search._given = Query(word="a" * length)
    return search._pack_place(number)


async def test_another_class_as_the_state_is_refused(rest, ada) -> None:
    for wrong, name in ((clicks.TARGET, "Target"), (None, "NoneType")):
        with pytest.raises(errors.ComponentError) as caught:
            await open_pages(rest, ada, Search(), wrong)
        assert str(caught.value) == (
            f"The button 'search' takes the state Query, but got {name}."
        )


class Renamed(models.Model, frozen=True, kw_only=True):
    text: str


class Longer(models.Model, frozen=True, kw_only=True):
    sort: str = "new"
    word: str
    maker_id: models.Snowflake | None = None


async def test_a_state_class_can_change(discord, rest, ada) -> None:
    class New(Search):
        state_type: Any = Longer

        @override
        async def show(self, state: Any, number: int) -> str:
            return f"{state.word} {state.sort}"

    class Other(Search):
        state_type: Any = Renamed

    seen = []
    message = await open_pages(rest, ada, Search(), CAT)
    for pages in (New(), Other()):
        registry = components.ComponentRegistry(rest)
        registry.add(pages)
        await clicks.press(registry, ada, "Next", message)
        seen.append(ada.answer.get("message", {}).get("content"))

    assert seen == ["cat new", "cat c"]  # The second changes nothing.
    assert clicks.shown(discord) == [OLD]


async def test_pages_that_start_to_carry_a_state_are_out_of_date(
    discord, rest, registry, ada
) -> None:
    class Before(components.Pages):
        name = "search"

        @override
        async def count(self) -> int:
            return 2

        @override
        async def show(self, number: int) -> str:
            return "x"

    context = interactions.InteractionContext(
        clicks.read(ada.use("open")), rest
    )
    await Before().open(context)
    registry.add(Search())
    await clicks.press(registry, ada, "Next", ada.answer["message"])

    assert clicks.shown(discord) == [OLD]


def test_mistakes_in_the_class_are_loud(registry) -> None:
    class Forgot(components.StatefulPages[Query]):
        name = "forgot"

        @override
        async def count(self, state: Query) -> int:
            return 1

        @override
        async def show(self, state: Query, number: int) -> str:
            return "x"

    class Few(Search):
        async def show(self, number: int) -> str:  # The state is missing.
            return "x"

    class Label(Search):
        next_label = "a" * 81

    for wrong, expected in [
        (Forgot(), "Forgot: it has Query in its brackets, but"),
        (Few(), "Few.show"),
        (Label(), "80"),
    ]:
        with pytest.raises(errors.ComponentError, match=expected):
            registry.add(wrong)
