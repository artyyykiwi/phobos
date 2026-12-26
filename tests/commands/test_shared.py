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
