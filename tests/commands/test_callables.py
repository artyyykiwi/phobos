"""Phobos sees what fits a call, and refuses only what could not work."""

import contextlib
import functools
import operator
import typing
from unittest import mock

import pytest

from phobos import callables
from phobos import commands
from phobos import components
from phobos import hooks
from phobos import interactions

if typing.TYPE_CHECKING:
    from nowhere import OnlyForTypeCheckers


async def exact(context) -> None: ...


async def more_with_default(context, sides=6, *, loud=False) -> None: ...


async def anything(*values, **settings) -> None: ...


async def only_types(context: "OnlyForTypeCheckers") -> None: ...


async def two(context, database) -> None: ...


def with_database(function):
    """Fills in a value, so the function inside takes more."""

    @functools.wraps(function)
    async def wrapper(context) -> None:
        await function(context, "database")

    return wrapper


class Object:
    async def __call__(self, context) -> None: ...

    async def method(self, context) -> None: ...

    @classmethod
    async def of_class(cls, context) -> None: ...

    @staticmethod
    async def alone(context) -> None: ...

    @contextlib.asynccontextmanager
    async def opens(self, context):
        yield

    @hooks.hook
    async def surrounds(self, context):
        yield


class Opener:
    @contextlib.asynccontextmanager
    async def __call__(self, context):
        yield


class PlainOpener:
    @staticmethod
    @contextlib.asynccontextmanager
    async def __call__(context):
        yield


class Counting(type):
    def __call__(cls, *values):
        return super().__call__(*values)


class Counted(metaclass=Counting):
    """Takes one value itself. Its objects take two."""

    def __init__(self, context) -> None: ...

    def __call__(self, context, database) -> None: ...


@contextlib.asynccontextmanager
async def opens(context):
    yield


@contextlib.asynccontextmanager
async def opens_two(context, database):
    yield


@pytest.mark.parametrize(
    "function",
    [
        exact,
        more_with_default,
        anything,
        only_types,
        with_database(two),
        functools.partial(two, database="here"),
        functools.partial(functools.partial(two, database="here")),
        lambda context: None,
        Object(),
        Object().method,
        Object().of_class,
        Object().alone,
        Object().opens,
        Object().surrounds,
        Opener(),
        PlainOpener(),
        opens,
        functools.partial(opens_two, database="here"),
        hooks.guild_only,
        hooks.Cooldown(1, seconds=1),
        hooks.Limit(1),
        Counted,
        # Python does not know what these take.
        operator.attrgetter("user.id"),
        str,
        {}.get,
    ],
)
def test_what_works_today_stays_fine(function) -> None:
    assert callables.find_problem(function, "context") == ""


async def none() -> None: ...


class Forgetful:
    async def no_self() -> None: ...

    async def no_context(self) -> None: ...

    async def __call__(self, context, sides) -> None: ...

    @contextlib.asynccontextmanager
    async def opens(self):
        yield


class ForgetfulOpener:
    @contextlib.asynccontextmanager
    async def __call__(self):
        yield


class SelflessCall:
    async def __call__() -> None: ...


@pytest.mark.parametrize(
    ("function", "text"),
    [
        (none, "it takes too few values. Phobos passes in context, so add"),
        (two, "it asks for 'database', but Phobos passes in only context"),
        (opens_two, "it asks for 'database'"),
        (Forgetful().no_self, "it must take self."),
        (Forgetful().no_context, "it takes too few values"),
        (Forgetful(), "it asks for 'sides'"),
        (functools.partial(two), "it asks for 'database'"),
        (functools.partial(two, "a", "b"), "it takes too few values"),
        (functools.partial(opens_two), "it asks for 'database'"),
        (Forgetful().opens, "it takes too few values"),
        (ForgetfulOpener(), "it takes too few values"),
        (SelflessCall(), "it must take self."),
        (Object.method, "it is a method, and there is no object to call"),
    ],
)
def test_what_could_not_work_is_explained_with_its_file(
    function, text
) -> None:
    problem = callables.find_problem(function, "context")

    assert text in problem
    assert f" It is in {__file__}, line " in problem


def test_the_line_is_the_right_one() -> None:
    line = two.__code__.co_firstlineno

    assert callables.find_problem(two, "context").endswith(f"line {line}.")


def test_a_function_that_gets_nothing_may_ask_for_nothing() -> None:
    assert callables.find_problem(none) == ""
    problem = callables.find_problem(exact)
    assert "asks for 'context', but Phobos passes in nothing." in problem


def test_a_function_can_call_its_context_self() -> None:
    async def in_a_class(self) -> None: ...

    assert callables.find_problem(in_a_class, "context") == ""


class Mixin:
    async def run(self, a, b, c) -> None: ...

    async def on_error(self, a, b, c) -> None: ...


class Roll(commands.Command, Mixin):
    async def run(self, context) -> None: ...


class RightClick(commands.UserCommand):
    async def run(self, context, person) -> None: ...


class Pick(components.Menu[components.Empty]):
    async def pick(self, context, state) -> None: ...


def test_a_method_is_compared_with_the_one_from_phobos() -> None:
    # A class of yours can have a method with the same name.
    assert callables.find_method_problem(Roll(), "run") == ""
    assert callables.find_method_problem(Roll(), "on_error") == ""
    assert callables.find_method_problem(RightClick(), "run") == ""
    problem = callables.find_method_problem(Pick(), "pick")
    assert "passes in context and state and values" in problem


def test_a_method_that_phobos_does_not_have_is_fine() -> None:
    assert callables.find_method_problem(Mixin(), "run") == ""


def plain(context) -> int: ...


def generator(context):
    yield


async def bare(context):
    yield


class AsyncBare:
    async def __call__(self, context):
        yield


@contextlib.contextmanager
def opens_sync(context):
    yield


@contextlib.contextmanager
async def opens_mixed(context):
    yield


@contextlib.asynccontextmanager
def opens_without_async(context):
    yield


@contextlib.asynccontextmanager
async def opens_without_yield(context): ...


def passes_on(function):
    """Returns what the function returns, so nobody knows its kind."""

    @functools.wraps(function)
    def wrapper(*values):
        return function(*values)

    return wrapper


LATE = [
    exact,
    Object(),
    Object().method,
    functools.partial(two, database="here"),
    functools.partial(Forgetful(), sides=6),
    generator,
    bare,
    AsyncBare(),
]
"""These run only after `await`, `for` or `async for`."""


@pytest.mark.parametrize("function", LATE)
def test_an_answer_that_phobos_needs_at_once_cannot_be_async(function) -> None:
    problem = callables.find_plain_problem(function, "context")

    assert problem.startswith("it has async or yield, but Phobos needs")
    assert f" It is in {__file__}, line " in problem


def test_a_mock_of_an_async_function_counts_as_one() -> None:
    assert callables.is_async(mock.AsyncMock())
    assert not callables.is_async(mock.Mock())
    assert not callables.can_open(mock.AsyncMock())


@pytest.mark.parametrize(
    "function", [plain, passes_on(exact), {}.get, str, print]
)
def test_an_ordinary_function_answers_at_once(function) -> None:
    assert callables.find_plain_problem(function, "context") == ""


def test_what_answers_at_once_must_fit_the_call_too() -> None:
    problem = callables.find_plain_problem(plain)
    assert "asks for 'context', but Phobos passes in nothing." in problem


@pytest.mark.parametrize(
    "function",
    [
        opens,
        functools.partial(opens_two, database="here"),
        Object().opens,
        Object().surrounds,
        Opener(),
        PlainOpener(),
        hooks.Limit(1),
        contextlib.asynccontextmanager(passes_on(bare)),
        contextlib.asynccontextmanager(AsyncBare()),
        contextlib.asynccontextmanager(functools.partial(bare)),
        # Nobody knows what these return.
        lambda context: contextlib.nullcontext(),
        contextlib.nullcontext,
        plain,
    ],
)
def test_what_could_open_something_is_let_through(function) -> None:
    assert callables.can_open(function)


@pytest.mark.parametrize(
    "function",
    [
        *LATE,
        opens_sync,
        opens_mixed,
        opens_without_async,
        opens_without_yield,
        functools.partial(opens_sync),
        contextlib.nullcontext(),
        5,
    ],
)
def test_what_could_never_open_anything_is_found(function) -> None:
    assert not callables.can_open(function)


def test_phobos_knows_its_own_methods() -> None:
    assert callables.is_from_phobos(interactions.Context.respond)
    assert not callables.is_from_phobos(Object().method)
    assert not callables.is_from_phobos(5)


class Store:
    """Has methods that somebody waits for, right and wrong ones."""

    async def save(self, thing) -> None: ...

    async def save_nothing(self) -> None: ...

    def save_at_once(self, thing) -> None: ...


def test_a_method_that_somebody_waits_for_is_checked() -> None:
    store = Store()

    assert not callables.find_waiting_problem(store.save, "thing")
    assert callables.find_waiting_problem(store.save_at_once, "thing") == (
        "Store.save_at_once must be written with async def, so it can wait."
    )
    problem = callables.find_waiting_problem(store.save_nothing, "thing")
    assert problem.startswith("Store.save_nothing cannot work, because ")
    assert "test_callables.py" in problem
