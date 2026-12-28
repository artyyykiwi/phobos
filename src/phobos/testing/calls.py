"""Writes down what a command asks of Discord."""

from collections.abc import AsyncGenerator
import datetime
import functools
import inspect
import types
from typing import Any, Final, TypeGuard, cast

import msgspec

from phobos import errors
from phobos import layouts
from phobos import models

_QUESTIONS: Final = (
    "download",
    "fetch_",
    "get_",
    "list_",
    "messages_",
    "search_",
)
"""How the calls begin that change nothing. Nobody makes one without a
need for the answer.
"""

_WITH_A_MESSAGE: Final[dict[str, frozenset[str]]] = {
    "edit_message": frozenset(),
    "send": frozenset({"reply_to", "stickers", "tts"}),
    "start_forum_thread": frozenset(
        {
            "applied_tags",
            "auto_archive_duration",
            "rate_limit_per_user",
            "reason",
            "stickers",
        }
    ),
}
"""Those that carry a message.

With them are the words that say something about the call. Every other
word is a part of the message, or it is wrong.
"""

_PLACES: Final[dict[str, tuple[str, ...]]] = {
    "edit_message": ("channel_id", "message_id", "message"),
    "send": ("channel_id", "message"),
    "start_forum_thread": ("channel_id", "name", "message"),
}
"""The names of what stands there without one."""

_LEFT_OUT: Final[dict[str, object]] = {
    "after": None,
    "before": None,
    "most": None,
    "poll": None,
    "previews": None,
    "reason": None,
    "reply_to": None,
    "silent": False,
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
    without a test, and is not in `calls`. So does a time without a time
    zone.

    To link an object of your own, use `connect` of this class, not
    `models.connect`. The class itself has none of the calls. A function
    that takes a whole `restful.RESTClient` gets it from `make_client`.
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
        self._kind: type[Any] = models.ModelCalls
        """Whose calls these are."""

        self._client: models.ModelCalls = self._make_calls()

    def connect[T](self, thing: T) -> T:
        """Returns a copy whose methods end up in `calls`.

        Args:
            thing: An object, an event or a list of them. It stays as it
                is. What cannot act, such as a number, comes back.
        """
        if isinstance(thing, msgspec.Struct):
            return models.connect(thing, self._client, guild_id=self._guild_id)
        if is_list(thing):
            return cast(T, type(thing)(map(self.connect, thing)))
        return thing

    def make_client[T](self, kind: type[T]) -> T:
        """Returns what stands in for the whole client of a bot.

        Every call of it ends up in `calls` too. `run` and `say` give it
        to a command that asks for `shared.Shared[restful.RESTClient]`.
        Only for a function that you call yourself, write this:

            rest = context.rest.make_client(restful.RESTClient)
            await welcome(event, rest)

        Args:
            kind: `restful.RESTClient`, or a class that extends it.

        Raises:
            ValueError: This class is no client.
        """
        if not is_client(kind):
            raise ValueError(
                f"{kind!r} cannot make the calls of Discord. Write "
                "make_client(restful.RESTClient)."
            )
        self._kind = kind
        return cast(T, self._make_calls())

    def _make_calls(self) -> Any:  # noqa: ANN401
        """Returns an object with all calls, and nothing else."""
        known = {
            name: functools.partial(self._find_kind(name), name)
            for name in _list_calls(self._kind)
        }
        if "send_message" in known:
            # The real one is a short name for `send` too.
            known["send_message"] = known["send"]
        return types.SimpleNamespace(**known)

    def _find_kind(self, name: str) -> Any:  # noqa: ANN401
        """Returns what a call does: it answers once, or many times."""
        if inspect.iscoroutinefunction(getattr(self._kind, name)):
            return self._answer
        return self._answer_often

    async def _answer(
        self, name: str, /, *arguments: object, **options: object
    ) -> object:
        """Answers a call that returns one object, or a list."""
        if name in _WITH_A_MESSAGE:
            named = dict(zip(_PLACES[name], arguments, strict=False))
            _check(name, named | options)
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
        _check_times(given)
        self.calls.append(Call(name=name, arguments=arguments, options=given))

    def _find_answer(self, name: str) -> Any:  # noqa: ANN401
        """Returns the answer that the test gave to a call.

        Raises:
            ValueError: It gave none, or `answers` has a wrong name. A
                command that catches `PhobosError` must not hide that.
            Exception: The answer itself is an error.
        """
        known = _list_calls(self._kind)
        for written in self.answers:
            if written not in known:
                raise ValueError(
                    f"`answers` has {written!r}, but there is no such call. "
                    f"The one right now is {name!r}."
                    f"{errors.did_you_mean(written, known)}"
                )
        # What an `async for` uses is always a question.
        is_question = name.startswith(_QUESTIONS) or (
            self._find_kind(name) == self._answer_often
        )
        if is_question and name not in self.answers:
            raise ValueError(
                f"{name} asks Discord for something, and the test gives no "
                f"answer. {_advise(name)}"
            )
        answer = self.answers.get(name)
        if isinstance(answer, Exception):
            raise answer
        return self.connect(answer)


def is_client(kind: type[object]) -> bool:
    """Whether a class can make the calls of Discord.

    It is `restful.RESTClient`, or extends it. An import of that one
    would load `aiohttp`, which no test of a command needs.
    """
    return _list_calls(models.ModelCalls) <= _list_calls(kind)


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


def _check(name: str, given: dict[str, Any]) -> None:
    """Refuses a message as the real client does, before it is sent.

    Raises:
        errors.InvalidMessageError: Discord would refuse it.
        ValueError: The call has no argument with such a name.
    """
    message = given.get("message", "")
    own = _WITH_A_MESSAGE[name]
    about = {*_PLACES[name], *own}
    parts = {key: value for key, value in given.items() if key not in about}
    layouts.check_words(name, parts, *sorted(own))
    layouts.check(
        layouts.join(message, **parts),
        stickers=given.get("stickers", ()),
        edits="message" if name == "edit_message" else None,
    )


def _check_times(options: dict[str, object]) -> None:
    """Refuses a time as the real client does, with the same words.

    An import of `restful` would load `aiohttp`. See `is_client`.

    Raises:
        ValueError: A time has no time zone.
    """
    for name, value in options.items():
        parts: tuple[object, ...] = (value,)
        if isinstance(value, msgspec.Struct):  # Such as a rule for events.
            parts = msgspec.structs.astuple(value)
        for part in parts:
            if isinstance(part, datetime.datetime) and part.tzinfo is None:
                raise ValueError(
                    f"The time in `{name}` has no time zone, so nobody knows "
                    "which moment it means. "
                    "`datetime.datetime.now(datetime.UTC)` has one."
                )


def _list_calls(kind: type[object]) -> frozenset[str]:
    """Returns the names of all that a client of this class can do."""
    return frozenset(name for name in dir(kind) if name[0] != "_")


def _advise(name: str) -> str:
    """Says how a test gives an answer."""
    return f'Write context.rest.answers["{name}"] = ... in the test.'


def is_list(value: object) -> TypeGuard[list[Any] | tuple[Any, ...]]:
    """Whether it holds several objects, for all type checkers."""
    return isinstance(value, list | tuple)
