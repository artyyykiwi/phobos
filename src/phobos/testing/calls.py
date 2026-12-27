"""Writes down what a command asks of Discord."""

from collections.abc import AsyncGenerator
import functools
import inspect
import types
from typing import Any, Final, TypeGuard, cast

import msgspec

from phobos import errors
from phobos import layouts
from phobos import models

_CALLS: Final = tuple(
    name for name in dir(models.ModelCalls) if name[0] != "_"
)
"""Everything that the methods of models can call."""

_QUESTIONS: Final = frozenset(
    name
    for name in _CALLS
    if name.startswith(("fetch_", "get_", "list_", "messages_", "search_"))
    or not inspect.iscoroutinefunction(getattr(models.ModelCalls, name))
)
"""Those that change nothing. Nobody makes one without a need for the
answer. All calls for an `async for` are here.
"""

_WITH_A_MESSAGE: Final = frozenset(
    {"edit_message", "send", "start_forum_thread"}
)
"""Those that carry a message. It is always the last one without a name.
"""

_LEFT_OUT: Final[dict[str, object]] = {
    "after": None,
    "before": None,
    "most": None,
    "reason": None,
    "reply_to": None,
    "stickers": [],
    "tts": False,
}
"""What says nothing here. For all others, None removes something."""


class Call(msgspec.Struct, frozen=True, kw_only=True):
    """One call of `restful.RESTClient` that a command has made."""

    name: str
    """The name of the method there, such as `create_guild_ban`."""

    arguments: tuple[Any, ...] = ()
    """The IDs, and what else has no name."""

    options: dict[str, Any] = {}
    """What the command has named. What it left out is not here."""


class FakeRESTClient:
    """What the methods of models call in a test. It has no network.

    The person, the options and the events of `testing` all use the one
    of their `FakeContext`. So a test can read what a command did:

        moderator = testing.FakeContext()
        await testing.run(kick, moderator, member=ada)
        assert moderator.rest.calls == [
            testing.Call(name="remove_guild_member", arguments=(2, 5))
        ]

    When a command needs an answer of Discord, the test gives it, under
    the name of the call:

        role = models.Role(id=models.Snowflake(7))
        moderator.rest.answers["create_guild_role"] = role

    It is a list for a call that returns several objects. If it is an
    error, the call raises it. Without an answer, a question such as
    `guild.fetch_roles()` fails, and all other calls return None.

    A message that is too long or empty raises an error, as it does
    without a test, and is not in `calls`.

    To link an object of your own, use `connect` of this class, not
    `models.connect`. The class itself has none of the calls.
    """

    def __init__(self, *, guild_id: int | None = None) -> None:
        """Prepares every call that models know.

        Args:
            guild_id: The server of members and roles, which do not say
                it themselves.
        """
        self.calls: list[Call] = []
        """What the last command asked for, the oldest first."""

        self.answers: dict[str, Any] = {
            # `User.send` needs this one before it can send anything.
            "open_direct_message": models.Channel(
                id=models.Snowflake(1), type=models.ChannelType.DM
            )
        }
        """What Discord answers, by the name of the call."""

        if guild_id is not None:
            # And this is how a command gets to its server.
            guild = models.Guild(id=models.Snowflake(guild_id))
            self.answers["get_guild"] = guild
        self._guild_id = guild_id
        self._client = cast(
            models.ModelCalls,
            types.SimpleNamespace(
                **{
                    name: functools.partial(self._find_kind(name), name)
                    for name in _CALLS
                }
            ),
        )

    def connect[T](self, thing: T) -> T:
        """Returns a copy whose methods end up in `calls`.

        Args:
            thing: An object, an event or a list of them. It stays as it
                is. What cannot act, such as a number, comes back.
        """
        if isinstance(thing, msgspec.Struct):
            return models.connect(thing, self._client, guild_id=self._guild_id)
        if _is_list(thing):
            return cast(T, type(thing)(map(self.connect, thing)))
        return thing

    def _find_kind(self, name: str) -> Any:  # noqa: ANN401
        """Returns what a call does: it answers once, or many times."""
        if inspect.iscoroutinefunction(getattr(models.ModelCalls, name)):
            return self._answer
        return self._answer_often

    async def _answer(
        self, name: str, /, *arguments: object, **options: object
    ) -> object:
        """Answers a call that returns one object, or a list."""
        if name in _WITH_A_MESSAGE:
            _check(arguments[-1], options)
        self._write_down(name, arguments, options)
        return self._find_answer(name)

    async def _answer_often(
        self, name: str, /, *arguments: object, **options: object
    ) -> AsyncGenerator[object]:
        """Answers a call that somebody uses with `async for`."""
        self._write_down(name, arguments, options)
        for each in self._find_answer(name):
            yield each

    def _write_down(
        self,
        name: str,
        arguments: tuple[object, ...],
        options: dict[str, object],
    ) -> None:
        """Remembers a call."""
        given = {
            key: value
            for key, value in options.items()
            if value is not msgspec.UNSET
            and not (key in _LEFT_OUT and value == _LEFT_OUT[key])
        }
        self.calls.append(Call(name=name, arguments=arguments, options=given))

    def _find_answer(self, name: str) -> Any:  # noqa: ANN401
        """Returns the answer that the test gave to a call.

        Raises:
            ValueError: It gave none, or `answers` has a wrong name. A
                command that catches `PhobosError` must not hide that.
            Exception: The answer itself is an error.
        """
        for written in self.answers:
            if written not in _CALLS:
                raise ValueError(
                    f"`answers` has {written!r}, but no method of a model "
                    f"makes such a call. The one right now is {name!r}."
                    f"{errors.did_you_mean(written, _CALLS)}"
                )
        if name in _QUESTIONS and name not in self.answers:
            raise ValueError(
                f"{name} asks Discord for something, and the test gives no "
                f"answer. {_advise(name)}"
            )
        answer = self.answers.get(name)
        if isinstance(answer, Exception):
            raise answer
        return self.connect(answer)


def explain(error: Exception, rest: FakeRESTClient) -> None:
    """Adds which calls returned None, if that can be the reason.

    Args:
        error: What a command has raised.
        rest: What the command has used.
    """
    names = [call.name for call in rest.calls if call.name not in rest.answers]
    if names and "NoneType" in str(error):
        error.add_note(
            "These calls returned None, because the test gives no answer: "
            f"{', '.join(dict.fromkeys(names))}. For the first one: "
            f"{_advise(names[0])}"
        )


def _check(message: Any, options: dict[str, Any]) -> None:  # noqa: ANN401
    """Refuses a message as the real client does, before it is sent.

    Raises:
        errors.InvalidMessageError: Discord would refuse it.
    """
    if isinstance(message, str):
        message = layouts.Message(content=message)
    layouts.check(message, stickers=options.get("stickers", ()))


def _advise(name: str) -> str:
    """Says how a test gives an answer."""
    return f'Write context.rest.answers["{name}"] = ... in the test.'


def _is_list(value: object) -> TypeGuard[list[Any] | tuple[Any, ...]]:
    """Whether it holds several objects, for all type checkers."""
    return isinstance(value, list | tuple)
