"""A client that only remembers what models asked of it."""

from collections.abc import AsyncGenerator
import functools
import inspect
from typing import Any

import msgspec

from phobos import models

NAMES = [name for name in dir(models.ModelCalls) if name[0] != "_"]
"""Every call that a method of a model can make."""


class Recorder:
    """Has every call of `models.ModelCalls`."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.answer: Any = None
        """What each call returns, or a function that makes it."""

        for name in NAMES:
            is_one = inspect.iscoroutinefunction(
                getattr(models.ModelCalls, name)
            )
            kind = self._answer if is_one else self._answer_often
            setattr(self, name, functools.partial(kind, name))

    @property
    def last(self) -> tuple[Any, ...]:
        """The name and the arguments of the last call."""
        name, arguments, options = self.calls[-1]
        given = {
            key: value
            for key, value in options.items()
            if value not in (None, msgspec.UNSET)
        }
        return (name, *arguments, given) if given else (name, *arguments)

    async def _answer(self, name: str, /, *values: Any, **options: Any) -> Any:
        self.calls.append((name, values, options))
        return self.answer(name) if callable(self.answer) else self.answer

    async def _answer_often(
        self, name: str, /, *values: Any, **options: Any
    ) -> AsyncGenerator[Any]:
        self.calls.append((name, values, options))
        for one in self.answer or ():
            yield one
