"""Timers whose functions ask for shared values."""

from collections.abc import Mapping
import inspect
from typing import Any

from phobos import callables
from phobos import errors
from phobos import shared as shared_lib
from phobos import signatures
from phobos import tasks


class SharedTimer(tasks.Timer):
    """A timer whose function asks for values, such as a database.

    `every`, `daily` and `scheduled` make one by themselves, and so does
    a marked method of a plugin. You need this only to stop the timer
    yourself:

        async def remind(bank: shared.Shared[Bank]) -> None: ...

        timer = plugins.SharedTimer(tasks.Every(hours=1), remind)
        stop = app.add_timer(timer)
    """

    def __init__(
        self,
        schedule: tasks.Schedule,
        function: signatures.Function,
        *,
        name: str | None = None,
    ) -> None:
        """Reads the function once. Nothing runs before `start`.

        Args:
            schedule: When to run, such as `tasks.Every`.
            function: An `async def` that asks for nothing but shared
                values.
            name: What the log calls it. Without one, the function gives
                its own name.

        Raises:
            errors.SignatureError: Phobos could not call the function.
            ValueError: It is no `async def`.
        """
        if not inspect.iscoroutinefunction(function):
            # `Timer` explains that, as it does without shared values.
            super().__init__(schedule, function, name=name)
        self._filled = _FilledFunction(function)
        super().__init__(
            schedule,
            self._filled.call,
            name=name or callables.get_name(function),
        )

    @property
    def needs(self) -> Mapping[str, type]:
        """The type of each shared value, by its parameter."""
        return self._filled.function.needs

    @property
    def values(self) -> shared_lib.Values:
        """Where the values come from.

        `add_timer` of a bot, and of the `Scope` of a plugin, sets it.
        """
        return self._filled.values

    @values.setter
    def values(self, values: shared_lib.Values) -> None:
        self._filled.values = values

    def list_missing(self) -> list[str]:
        """Returns one sentence for each value that nobody shared."""
        return self.values.list_missing(self.name, self.needs)


class _FilledFunction:
    """A function together with the values that it gets.

    The timer calls this. If it called a method of its own, it would
    hold itself, and Python would clean it up only much later.
    """

    def __init__(self, function: signatures.Function) -> None:
        self.function = signatures.SharedFunction(function, given=())
        self.values = shared_lib.Values()

    async def call(self) -> Any:  # noqa: ANN401 - nobody reads it.
        """Runs the function once, and closes what was opened for it."""
        return await self.function.call(self.values)


def make_timer(
    schedule: tasks.Schedule, function: signatures.Function
) -> tasks.Timer:
    """Makes the right timer for a function.

    Args:
        schedule: When to run.
        function: An `async def` that asks for nothing, or for shared
            values.

    Raises:
        errors.SignatureError: A shared value is written the wrong way.
        ValueError: The function is no `async def`, or it asks for
            something else.
    """
    if not inspect.iscoroutinefunction(function):
        return tasks.Timer(schedule, function)  # It says what is wrong.
    problem = callables.find_problem(function)
    if _asks_for_shared(function, must_read=bool(problem)):
        return SharedTimer(schedule, function)
    if problem:
        raise ValueError(
            f"{callables.get_name(function)} cannot be a timer, because "
            f"{problem} For a value that the bot shares, write "
            "shared.Shared[...] around its type."
        )
    return tasks.Timer(schedule, function)


def _asks_for_shared(
    function: signatures.Function, *, must_read: bool
) -> bool:
    """Whether a function wants a shared value.

    Raises:
        errors.SignatureError: A type cannot be read, but somebody has
            to fill the parameter.
    """
    try:
        parameters = signatures.read_parameters(function, given=0)
    except errors.SignatureError:
        if must_read:
            raise
        return False  # It runs without any value, so nobody asks.
    return any(parameter.is_shared for parameter in parameters)
