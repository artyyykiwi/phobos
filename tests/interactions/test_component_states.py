"""The data of a button survives updates, and wrong data does no harm."""

import base64
from collections.abc import AsyncIterator, Awaitable, Callable
import datetime
import enum
import json
import logging
import traceback
from typing import Any, Literal
import zlib

import msgspec
import pytest

import fake_discord
from fake_discord import rest as fake_rest
from phobos import components
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import models
from phobos import restful

type Click = Callable[[str, type[models.Model]], Awaitable[Any]]

OUT_OF_DATE = "This button is out of date."


@pytest.fixture
async def click() -> AsyncIterator[Click]:
    """Clicks a button with some data, in a bot with some state class.

    It returns the state that the bot gets, or what the person reads.
    """
    async with (
        fake_discord.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as rest,
    ):
        ada = fake_discord.FakePerson(discord)

        async def do(custom_id: str, kind: type[models.Model]) -> Any:
            got: list[Any] = []

            @components.button("x", "Go", kind)
            async def go(context: interactions.Context, state) -> None:
                got.append(state)

            registry = components.ComponentRegistry(rest)
            registry.add(go)
            before = len(discord.channels[0])
            raw = ada.click(custom_id, ada.write("Hi"))
            event = events.decode(
                "INTERACTION_CREATE", json.dumps(raw).encode()
            )
            assert isinstance(event, events.InteractionCreate)
            await registry.handle(event)
            for message in discord.channels[0][before:]:
                assert message["flags"] & 64, "Everybody reads it"
                got.append(message["content"])
            (one,) = got
            return one

        yield do


def pack(state: models.Model, name: str = "x") -> str:
    """Returns what a button carries."""

    @components.button(name, "Go", type(state))
    async def go(context: interactions.Context, state) -> None: ...

    data = go.build(state).custom_id
    assert data is not None
    return data


def make_state(name: str = "State", /, **fields) -> type[models.Model]:
    """Returns a state as somebody could write it in another version."""
    return msgspec.defstruct(
        name,
        [(key, *kind) for key, kind in fields.items()],
        bases=(models.Model,),
        frozen=True,
        kw_only=True,
    )


class Report(models.Model, frozen=True, kw_only=True):
    user_id: models.Snowflake
    reason: str


async def test_the_form_on_the_wire_never_changes(click) -> None:
    # Old messages hold exactly this. If this test fails, their buttons
    # stop working after an update of Phobos.
    report = Report(user_id=models.Snowflake(1234567890123456789), reason="é")
    old = "x~amgYgZKiw6nPESIQ9H3pgRU"

    assert pack(report) == old
    assert await click(old, Report) == report
    assert pack(components.Empty()) == "x~"


ID = (models.Snowflake,)
PAGE = (int, 0)
OLD = make_state(owner_id=ID, note_id=ID, page=PAGE)
OLD_DATA = pack(
    OLD(owner_id=models.Snowflake(5), note_id=models.Snowflake(6), page=2)
)


@pytest.mark.parametrize(
    "fields",
    [
        {"owner_id": ID, "note_id": ID, "page": PAGE, "size": (int, 9)},
        {"a": (int, 9), "owner_id": ID, "note_id": ID, "page": PAGE},
        {
            "a": (int, 1),
            "note_id": ID,
            "more": (str, "m"),
            "p": (int, 3),
            "owner_id": ID,
            "page": PAGE,
            "z": (tuple[int, ...], ()),
        },
    ],
    ids=["after", "before", "many"],
)
async def test_a_new_field_with_a_default_keeps_old_buttons_alive(
    click, fields
) -> None:
    new = make_state(**fields)

    found = await click(OLD_DATA, new)

    ids = models.Snowflake(5), models.Snowflake(6)
    assert found == new(owner_id=ids[0], note_id=ids[1], page=2)


@pytest.mark.parametrize(
    "new",
    [
        make_state(page=PAGE, note_id=ID, owner_id=ID),
        make_state(owner_id=ID, note_id=(models.Snowflake, None), page=(int,)),
        make_state("Other", owner_id=ID, note_id=(int,), page=(int | None,)),
    ],
    ids=["order", "defaults", "types"],
)
async def test_other_harmless_changes_keep_old_buttons_alive(
    click, new
) -> None:
    found = await click(OLD_DATA, new)

    assert (found.owner_id, found.note_id, found.page) == (5, 6, 2)


@pytest.mark.parametrize(
    "new",
    [
        make_state(owner_id=ID, page=PAGE),
        make_state(owner_id=ID, page_id=ID, page=PAGE),
        make_state(owner_id=(*ID, None), note_id=ID, number=PAGE),
        make_state(owner_id=ID, note_id=ID, page=PAGE, needed=(int,)),
        make_state(owner_id=ID, note_id=ID, page=(str, "0")),
        make_state(owner_id=ID, note_id=ID, page=(Literal[0, 1], 0)),
        components.Empty,
    ],
    ids=["removed", "renamed", "default", "needed", "type", "value", "all"],
)
async def test_after_other_changes_an_old_button_is_out_of_date(
    click, new
) -> None:
    # Above all, no value may end up in another field.
    assert await click(OLD_DATA, new) == OUT_OF_DATE


async def test_a_field_can_get_a_new_name_in_the_code_alone(click) -> None:
    old_name = msgspec.field(name="owner_id")
    new = make_state(
        author_id=(models.Snowflake, old_name), note_id=ID, page=PAGE
    )

    assert (await click(OLD_DATA, new)).author_id == 5


async def test_an_empty_state_can_grow(click) -> None:
    assert (await click("x~", make_state(page=(int, 3)))).page == 3
    assert await click("x~", make_state(page=(int,))) == OUT_OF_DATE


class Size(enum.StrEnum):
    SMALL = "s"


async def test_a_state_can_hold_more_than_ids(click) -> None:
    kind = make_state(
        size=(Size,),
        ids=(tuple[models.Snowflake, ...],),
        counts=(dict[models.Snowflake, int],),
        until=(datetime.date,),
        text=(str,),
        number=(float,),
        nothing=(int | None,),
        yes=(bool,),
    )
    ids = (models.Snowflake(2**64 - 1), models.Snowflake(0))
    whole = kind(
        size=Size.SMALL,
        ids=ids,
        counts={ids[0]: 3},
        until=datetime.date(2026, 12, 31),
        text="Zoë 🎲",
        number=0.5,
        nothing=None,
        yes=True,
    )

    assert await click(pack(whole), kind) == whole


def encode(names: str, values: object) -> str:
    """Writes data as somebody could who knows the form."""
    mark = zlib.crc32(names.encode()).to_bytes(4)
    raw = mark + msgspec.msgpack.encode(values)
    return "x~" + base64.urlsafe_b64encode(raw).decode().rstrip("=")


NAMES = "note_id owner_id page"


@pytest.mark.parametrize(
    "data",
    [
        "x~~",
        "x~é",
        "x~!!!!",
        "x~A",
        "x~AAAA",
        "x~" + "A" * 98,
        f"{OLD_DATA}~",
        f"{OLD_DATA[:6]}!!!!{OLD_DATA[6:]}",
        f"{OLD_DATA}A",
        OLD_DATA[:-2],
        encode(NAMES, [6, 5]),
        encode(NAMES, [6, 5, 2, 2]),
        encode(NAMES, [6, "5a", 2]),
        encode(NAMES, [6, None, 2]),
        encode(NAMES, [6, True, 2]),
        encode(NAMES, [6, 5, 2.5]),
        encode(NAMES, {"page": 1}),
        encode(NAMES, 7),
        encode("", []),
    ],
)
async def test_wrong_data_never_crashes(click, caplog, data) -> None:
    assert await click(data, OLD) == OUT_OF_DATE

    (record,) = caplog.records
    assert (record.levelno, record.exc_info) == (logging.WARNING, None)
    assert record.message.startswith("Someone used an old button 'x'. Its ")


async def test_private_data_stays_out_of_the_log(click, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    private = make_state(word=(str,))
    data = pack(private(word="hunter2"))

    for kind in (make_state(word=(int,)), make_state(word=(Size,))):
        assert await click(data, kind) == OUT_OF_DATE

    assert "hunter2" not in caplog.text
    assert data.partition("~")[2] not in caplog.text


# Building.


IDS = make_state(ids=(tuple[models.Snowflake, ...],))


def make_ids(number: int, largest: int = 2**64 - 1) -> models.Model:
    ids = tuple(models.Snowflake(largest - each) for each in range(number))
    return IDS(ids=ids)


def test_data_that_does_not_fit_raises_when_the_button_is_built() -> None:
    # The docs promise "a few IDs". With 15 letters for the name, these
    # are six.
    name = "report-explains"
    assert len(name) == 15
    assert len(pack(make_ids(6), name)) == 96

    with pytest.raises(errors.PayloadTooLargeError) as caught:
        pack(make_ids(7), name)

    text = str(caught.value)
    assert "'report-explains' has a custom_id of 108 characters" in text
    assert "Discord allows 100" in text
    assert "The name takes 15 of them, and the State 92" in text
    assert "put only its ID into the state" in text


def test_the_error_does_not_show_the_data() -> None:
    kind = make_state(word=(str,))

    with pytest.raises(errors.PayloadTooLargeError) as caught:
        pack(kind(word="hunter2" * 20))

    assert "hunter2" not in str(caught.value)


def test_exactly_100_characters_fit() -> None:
    kind = make_state(text=(str,))

    assert len(pack(kind(text="a" * 64), "abcd")) == 100
    with pytest.raises(errors.PayloadTooLargeError, match="101 characters"):
        pack(kind(text="a" * 65), "abcd")


@pytest.mark.parametrize(
    ("kind", "value", "expected"),
    [
        (str, models.Secret("hunter2"), "Secret cannot be in it"),
        (int, object(), "object cannot be in it"),
        (int, "hunter2", "The value of 'value' does not fit its type"),
        (Size, "hunter2", "The value of 'value' does not fit its type"),
        (models.Snowflake, 2**64, "cannot carry State"),
        (models.Snowflake, "hunter2", "The value of 'value' does not fit"),
    ],
)
def test_a_value_that_cannot_travel_raises_at_once(
    kind, value, expected
) -> None:
    with pytest.raises(errors.ComponentError, match=expected) as caught:
        pack(make_state(value=(kind,))(value=value))

    assert "The button 'x' cannot carry" in str(caught.value)
    # The log gets this error, with everything that led to it.
    assert "hunter2" not in "".join(traceback.format_exception(caught.value))


def test_a_state_of_another_class_raises_at_once() -> None:
    @components.button("x", "Go", components.Empty)
    async def go(
        context: interactions.Context, state: components.Empty
    ) -> None: ...

    wrong: Any = IDS(ids=())

    with pytest.raises(
        errors.ComponentError, match="takes the state Empty, but got State"
    ):
        go.build(wrong)
