"""Functions get their database, and it closes when they are done."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib

import pytest

from phobos import errors
from phobos import shared


class Database:
    """Something that lives as long as the bot."""


class FakeDatabase(Database):
    """What a test shares instead."""


class Transaction:
    """Something that is new for each call."""

    def __init__(self, log: list[str]) -> None:
        self.log = log


def values_with_transaction(log: list[str]) -> shared.Values:
    @contextlib.asynccontextmanager
    async def transaction() -> AsyncGenerator[Transaction]:
        log.append("open")
        try:
            yield Transaction(log)
        except LookupError:
            log.append("undo")
            raise
        else:
            log.append("save")
        finally:
            log.append("close")

    values = shared.Values()
    values.put_opener(Transaction, transaction)
    return values


async def test_a_value_is_found_by_its_type() -> None:
    database = Database()
    values = shared.Values()
    values.put(Database, database)

    async with values.open({"db": Database}) as given:
        assert given == {"db": database}


async def test_a_later_value_replaces_the_first() -> None:
    fake = FakeDatabase()
    values = shared.Values()
    values.put(Database, Database())
    values.put(Database, fake)

    async with values.open({"db": Database}) as given:
        assert given["db"] is fake


async def test_an_opened_value_closes_after_each_call() -> None:
    log: list[str] = []
    values = values_with_transaction(log)

    async with values.open({"first": Transaction}) as given:
        first = given["first"]
        assert log == ["open"]
    assert log == ["open", "save", "close"]

    async with values.open({"second": Transaction}) as given:
        assert given["second"] is not first


async def test_an_opened_value_sees_the_error_of_a_failed_call() -> None:
    log: list[str] = []
    values = values_with_transaction(log)

    with pytest.raises(LookupError, match="no coins"):
        async with values.open({"current": Transaction}):
            raise LookupError("no coins")

    assert log == ["open", "undo", "close"]


async def test_an_opened_value_cannot_hide_the_error() -> None:
    @contextlib.asynccontextmanager
    async def forgetful() -> AsyncGenerator[Transaction]:
        with contextlib.suppress(LookupError):
            yield Transaction([])

    values = shared.Values()
    values.put_opener(Transaction, forgetful)

    with pytest.raises(LookupError):
        async with values.open({"current": Transaction}):
            raise LookupError


async def test_an_opened_value_cannot_hide_that_the_call_was_cancelled() -> (
    None
):
    @contextlib.asynccontextmanager
    async def greedy() -> AsyncGenerator[Transaction]:
        with contextlib.suppress(BaseException):
            yield Transaction([])

    values = shared.Values()
    values.put_opener(Transaction, greedy)

    with pytest.raises(asyncio.CancelledError):
        async with values.open({"current": Transaction}):
            raise asyncio.CancelledError


async def test_one_call_opens_one_value_for_two_parameters() -> None:
    log: list[str] = []
    values = values_with_transaction(log)

    async with values.open({"a": Transaction, "b": Transaction}) as given:
        assert given["a"] is given["b"]

    assert log.count("open") == 1


def test_an_opener_that_wants_something_raises_at_once() -> None:
    @contextlib.asynccontextmanager
    async def transaction(database) -> AsyncGenerator[Transaction]:
        yield Transaction([])

    values = shared.Values()

    with pytest.raises(
        errors.SignatureError, match=r"transaction: .*'database'.*\.py, line"
    ):
        values.put_opener(Transaction, transaction)
    assert values.list_missing("/coins", {"now": Transaction})


def test_an_opener_that_opens_nothing_raises_at_once() -> None:
    @contextlib.contextmanager
    def without_async():
        yield 5

    async def without_mark():
        yield 5

    async def without_yield(): ...

    values = shared.Values()

    for wrong in (without_async, without_mark, without_yield):
        with pytest.raises(errors.SignatureError) as caught:
            values.put_opener(int, wrong)
        text = str(caught.value)
        assert text.startswith(f"{wrong.__name__}: ")
        assert "@contextlib.asynccontextmanager above it" in text
    with pytest.raises(errors.SignatureError, match="asynccontextmanager"):
        values.put_opener(int, contextlib.nullcontext(5))
    assert values.list_missing("/coins", {"now": int})


async def test_an_opener_can_be_a_class_or_a_method() -> None:
    class Pool:
        async def __aenter__(self) -> str:
            return "class"

        async def __aexit__(self, *_: object) -> None: ...

        @contextlib.asynccontextmanager
        async def acquire(self, seconds=5):
            yield "method"

        @contextlib.asynccontextmanager
        async def acquire_soon(self, seconds):
            yield "method"

    values = shared.Values()

    for opener, expected in (
        (Pool, "class"),
        (Pool().acquire, "method"),
        (lambda: Pool().acquire(), "method"),
    ):
        values.put_opener(str, opener)
        async with values.open({"name": str}) as given:
            assert given == {"name": expected}
    with pytest.raises(errors.SignatureError, match="asks for 'seconds'"):
        values.put_opener(str, Pool().acquire_soon)


async def test_a_failed_opener_closes_the_ones_before_it() -> None:
    log: list[str] = []
    values = values_with_transaction(log)

    @contextlib.asynccontextmanager
    async def broken() -> AsyncGenerator[Database]:
        raise LookupError("no connection")
        yield Database()

    values.put_opener(Database, broken)

    with pytest.raises(LookupError, match="no connection"):
        async with values.open({"a": Transaction, "b": Database}):
            pytest.fail("The call must not start.")

    assert log == ["open", "undo", "close"]


@pytest.mark.parametrize(
    "error",
    [ConnectionError("no way there"), errors.CheckFailedError("No account.")],
    ids=["mistake", "refusal"],
)
async def test_an_opened_value_cannot_hide_that_the_next_one_failed(
    error,
) -> None:
    @contextlib.asynccontextmanager
    async def forgetful() -> AsyncGenerator[Transaction]:
        with contextlib.suppress(Exception):
            yield Transaction([])

    @contextlib.asynccontextmanager
    async def broken() -> AsyncGenerator[Database]:
        raise error
        yield Database()

    values = shared.Values()
    values.put_opener(Transaction, forgetful)
    values.put_opener(Database, broken)

    with pytest.raises(type(error)) as caught:
        async with values.open({"a": Transaction, "b": Database}):
            pytest.fail("The call must not start.")
    assert caught.value is error


def test_missing_values_are_listed_with_the_fix() -> None:
    values = shared.Values()
    values.put(Transaction, Transaction([]))
    needs = {"current": Transaction, "database": Database}

    assert values.list_missing("/coins", needs) == [
        "/coins wants 'database', but no Database was shared. "
        "Call share(Database, ...) first."
    ]


async def test_a_missing_value_is_an_error_when_it_is_opened() -> None:
    with pytest.raises(errors.NotSharedError, match=r"share\(Database"):
        async with shared.Values().open({"database": Database}):
            pytest.fail("The call must not start.")
