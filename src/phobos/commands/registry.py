"""Knows all commands of a bot, and runs them."""

from collections.abc import Callable, Coroutine, Mapping, Sequence
import functools
import logging
from typing import Any, Final, TypeGuard, override

from phobos import errors
from phobos import events
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import models
from phobos import shared as shared_lib
from phobos import signatures
from phobos.commands import base
from phobos.commands import classes
from phobos.commands import clicks
from phobos.commands import finding
from phobos.commands import functions
from phobos.commands import groups
from phobos.commands import reading
from phobos.commands import rules
from phobos.commands import shelves

_log = logging.getLogger(__name__)

_LIMITS: Final = {
    models.CommandType.CHAT_INPUT: 100,
    models.CommandType.USER: 15,
    models.CommandType.MESSAGE: 15,
}
"""How many commands of each kind one bot can have."""


class CommandRegistry(groups.CommandHolder):
    """All commands of a bot, in any style.

    It answers whatever `handle` gets, from the gateway or from a web
    server.
    """

    def __init__(
        self,
        rest: interactions.AnswerCalls,
        *,
        shared: shared_lib.Values | None = None,
        checks: Sequence[hooks_lib.Check] = (),
        hooks: Sequence[hooks_lib.Hook] = (),
        supervisor: interactions.Supervisor | None = None,
    ) -> None:
        """Starts without commands.

        Args:
            rest: What sends the answers, such as a `RESTClient`.
            shared: What functions can ask for. Without it, the registry
                has its own.
            checks: They run before the checks of every command.
            hooks: They run around the hooks of every command.
            supervisor: What deals with errors. Without it, the registry
                has its own.

        Raises:
            errors.CommandError: A check or a hook could not work.
        """
        rules.check_surroundings(type(self).__name__, checks, hooks)
        self.shared = shared_lib.Values() if shared is None else shared
        self._rest = rest
        self._checks = checks
        self._hooks = hooks
        self._supervisor = supervisor or interactions.Supervisor()
        self._error_handler: signatures.SharedFunction | None = None
        self._shelf = shelves.Shelf(_LIMITS)

    @override
    def add(
        self,
        command: base.AnyCommand,
        *,
        checks: Sequence[hooks_lib.Check] = (),
        hooks: Sequence[hooks_lib.Hook] = (),
        is_enabled: Callable[[int], bool] | None = None,
    ) -> Callable[[], None]:
        """Adds a command, a group or a right click.

        Args:
            command: An object, not a class.
            checks: They run before its own checks. A plugin has some.
            hooks: They run around its own hooks. A plugin has some.
            is_enabled: Says if it works in the server with this ID.
                Without it, it works everywhere.

        Returns:
            A function that removes it again. If someone uses it at that
            moment, this goes on. A second call does nothing.

        Raises:
            errors.CommandError: Something in it is wrong, or its name
                is taken.
        """
        return self._shelf.put(
            shelves.Placed(
                command=command,
                checks=checks,
                hooks=hooks,
                is_enabled=is_enabled,
            )
        )

    def handles_errors[F: functions.ErrorFunction](self, function: F) -> F:
        """Marks the function that gets every error nobody else handled.

        Without one, the log gets the error, and the person reads one
        short sentence. A later function replaces the first one.

        Args:
            function: An `async def`. After the context and the error,
                it can ask for shared values.

        Raises:
            errors.SignatureError: Phobos could not call the function.
        """
        handler = signatures.SharedFunction(
            function, given=(interactions.Context, Exception)
        )
        self._error_handler = handler
        self._supervisor.error_handler = functools.partial(
            handler.call, self.shared
        )
        return function

    def payload(self) -> list[models.ApplicationCommand]:
        """Returns what `rest.set_commands` uploads.

        Upload only when it has changed, because Discord limits how many
        commands a bot can create in a day.

        Raises:
            errors.CommandError: A group has become too large.
        """
        found: list[models.ApplicationCommand] = []
        for placed in self._shelf.content:
            model = placed.command.to_model()
            if model is not None:
                # A group can grow after somebody added it.
                rules.check_size(placed.command.describe(), model)
                found.append(model)
        return found

    def list_missing(self) -> list[str]:
        """Returns one sentence for each thing that is not there yet.

        That is a shared value, a function that suggests values, or a
        command in a group. Look at this before the bot connects.
        """
        sentences = [
            sentence
            for placed in self._shelf.content
            for sentence in placed.command.list_missing(
                shelves.write_name(
                    placed.command.command_type, placed.command.name
                ),
                self.shared,
            )
        ]
        if (handler := self._error_handler) is not None:
            sentences += self.shared.list_missing(handler.name, handler.needs)
        return sentences

    def find(
        self, words: Sequence[str]
    ) -> finding.FoundCommand[classes.Command] | None:
        """Finds the command that someone wrote in a chat message.

        Args:
            words: The words after the prefix. Names and aliases work.
                More words can follow, so `found.path` says how many
                belong to the command.
        """
        found = self._find(None, words)
        return found if found is not None and _has_options(found) else None

    def find_group(self, words: Sequence[str]) -> finding.FoundGroup | None:
        """Finds a group that someone wrote without a command of it.

        Ask for this when `find` finds nothing.

        Args:
            words: The words after the prefix.

        Returns:
            The innermost group, or `None` if no group has this name or
            nothing in it is for chat.
        """
        shelf = self._shelf
        path: list[str] = []
        names: tuple[str, ...] = ()
        is_enabled = None
        for word in words:
            placed = shelf.find((None, word))
            if placed is None or not isinstance(placed.command, groups.Group):
                break
            shelf = placed.command.shelf
            inside = _list_words(shelf)
            if not inside:
                break  # All of it is only for slash.
            path.append(word)
            names = inside
            is_enabled = is_enabled or placed.is_enabled
        if not path:
            return None
        return finding.FoundGroup(
            path=tuple(path), names=names, is_enabled=is_enabled
        )

    async def run(
        self,
        found: finding.FoundCommand[classes.Command],
        context: interactions.Context,
        values: Mapping[str, Any],
    ) -> None:
        """Runs a command with its hooks and checks.

        Slash commands, chat commands and tests all come through here.
        No error gets out.

        Args:
            found: The command.
            context: Who wants it.
            values: The value for each option. An option with a default
                can be missing.
        """
        use = found.command.prepare(self.shared)
        use.fill_in(values)
        await self._supervise(
            found, use, context, functools.partial(use.run, context)
        )

    async def handle(self, event: events.InteractionCreate) -> None:
        """Runs what someone used, or suggests what they could enter.

        It ignores buttons and forms.
        """
        match event.type:
            case models.InteractionType.APPLICATION_COMMAND:
                await self._use(event)
            case models.InteractionType.APPLICATION_COMMAND_AUTOCOMPLETE:
                await self._suggest(event)
            case _:
                pass

    async def _use(self, event: events.InteractionCreate) -> None:
        """Runs a slash command or a right click."""
        data = event.data
        context = interactions.InteractionContext(event, self._rest)
        found = self._find(_kind_of(data), data.path)
        try:
            if found is not None and _has_options(found):
                values = reading.read_all(found.command.options, data)
                await self.run(found, context, values)
            elif found is not None and _has_target(found):
                await self._click(found, context, data)
            else:
                raise errors.BadValueError(reading.OUTDATED)
        except errors.BadValueError as refusal:
            _log.warning(
                "Discord has another form of %s than this bot. Upload the "
                "commands with rest.set_commands.",
                shelves.write_name(_kind_of(data), " ".join(data.path)),
            )
            await self._supervisor.tell(context, str(refusal))

    async def _click(
        self,
        found: finding.FoundCommand[clicks.ClickCommand[Any]],
        context: interactions.Context,
        data: models.InteractionData,
    ) -> None:
        """Runs a right click."""
        target = found.command.find_target(data)
        if target is None:
            raise errors.BadValueError(reading.OUTDATED)
        use = found.command.prepare(self.shared)
        await self._supervise(
            found, use, context, functools.partial(use.run, context, target)
        )

    async def _supervise(
        self,
        found: finding.FoundCommand[Any],
        use: base.RunnableCommand,
        context: interactions.Context,
        work: Callable[[], Coroutine[Any, Any, None]],
    ) -> None:
        """Does the work inside the hooks, and deals with its errors.

        Args:
            found: What people asked for.
            use: The copy of the command for this use.
            context: Who wants it.
            work: What the command itself does.
        """
        context.is_private = use.ephemeral
        await self._supervisor.run(
            functools.partial(found.surround, context, work),
            context,
            name=found.name,
            on_error=use.on_error,
        )

    async def _suggest(self, event: events.InteractionCreate) -> None:
        """Answers someone who types in an option."""
        data = event.data
        found = self._find(_kind_of(data), data.path)
        written = next((each for each in data.inputs if each.focused), None)
        if (
            found is None
            or written is None
            or not _has_options(found)
            or written.name not in found.command.options
        ):
            return  # Discord has an old form of the command.
        choices: Sequence[models.CommandChoice[Any]] = ()
        try:
            choices = await interactions.perform(
                self._find_choices(found, event, written)
            )
        except errors.CheckFailedError:
            pass  # Suggestions can tell things that are private.
        except Exception:  # Any code can be in there.
            _log.exception("The suggestions of %s failed", found.name)
        try:
            await self._rest.create_answer(
                event.id,
                event.token,
                interactions.AnswerKind.SUGGESTIONS,
                {"choices": choices},
            )
        except Exception as error:  # Not every text can be sent.
            _log.warning("%s could not suggest values. %s", found.name, error)

    async def _find_choices(
        self,
        found: finding.FoundCommand[classes.Command],
        event: events.InteractionCreate,
        written: models.CommandInput,
    ) -> Sequence[models.CommandChoice[Any]]:
        """Asks the command, but only for people who may use it."""
        context = interactions.InteractionContext(event, self._rest)
        found.check_server(context)
        await found.check(context, is_use=False)
        use = found.command.prepare(self.shared)
        use.fill_in(reading.read_some(use.options, event.data))
        text = "" if written.value is None else str(written.value)
        return await use.find_choices(written.name, text)

    def _find(
        self, kind: models.CommandType | None, names: Sequence[str]
    ) -> finding.FoundCommand[base.RunnableCommand] | None:
        """Goes from the first name to the command, through its groups.

        Args:
            kind: What people used. `None` is a chat message.
            names: The names of the groups and the command.
        """
        shelf = self._shelf
        path: list[str] = []
        checks = [*self._checks]
        hooks = [*self._hooks]
        is_enabled = None
        for name in names:
            placed = shelf.find((kind, name))
            if placed is None:
                return None
            command = placed.command
            path.append(command.name)
            checks += (*placed.checks, *command.checks)
            hooks += (*placed.hooks, *command.hooks)
            is_enabled = is_enabled or placed.is_enabled
            if isinstance(command, groups.Group):
                shelf = command.shelf
            elif isinstance(command, base.RunnableCommand):
                return finding.FoundCommand(
                    command=command,
                    path=tuple(path),
                    checks=tuple(checks),
                    hooks=tuple(hooks),
                    is_enabled=is_enabled,
                )
        return None


def _kind_of(data: models.InteractionData) -> models.CommandType:
    """Says how someone used a command. It was no chat message."""
    return data.type or models.CommandType.CHAT_INPUT


def _list_words(shelf: shelves.Shelf) -> tuple[str, ...]:
    """Returns the names that work in chat, without aliases."""
    return tuple(
        name
        for placed in shelf.content
        if shelf.find((None, name := placed.command.name)) is placed
        and (
            not isinstance(placed.command, groups.Group)
            or _list_words(placed.command.shelf)
        )
    )


def _has_options(
    found: finding.FoundCommand[Any],
) -> TypeGuard[finding.FoundCommand[classes.Command]]:
    """Whether this is a command and no right click."""
    return isinstance(found.command, classes.Command)


def _has_target(
    found: finding.FoundCommand[Any],
) -> TypeGuard[finding.FoundCommand[clicks.ClickCommand[Any]]]:
    """Whether this is a right click."""
    return isinstance(found.command, clicks.ClickCommand)
