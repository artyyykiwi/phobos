"""Knows all commands of a bot, and runs them."""

from collections.abc import Callable, Mapping, Sequence
import functools
import logging
from typing import Any, Final, TypeGuard, Unpack, override

from phobos import errors
from phobos import events
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import models
from phobos.commands import base
from phobos.commands import classes
from phobos.commands import clicks
from phobos.commands import finding
from phobos.commands import groups
from phobos.commands import reading
from phobos.commands import rules
from phobos.commands import shelves
from phobos.commands import suggesting

_log = logging.getLogger(__name__)

_LIMITS: Final = {
    models.CommandType.CHAT_INPUT: 100,
    models.CommandType.USER: 15,
    models.CommandType.MESSAGE: 15,
}
"""How many commands of each kind one bot can have."""


class CommandRegistry(groups.CommandHolder, hooks_lib.Registry):
    """All commands of a bot, in any style.

    It answers whatever `handle` gets, from the gateway or from a web
    server.
    """

    def __init__(
        self,
        rest: interactions.AnswerCalls,
        **settings: Unpack[hooks_lib.RegistrySettings],
    ) -> None:
        """Starts without commands.

        Args:
            rest: What sends the answers, such as a `RESTClient`.
            **settings: See `hooks.RegistrySettings`.

        Raises:
            errors.CommandError: A check or a hook could not work.
        """
        super().__init__(rest, **settings)
        self._shelf = shelves.Shelf(_LIMITS)

    @override
    def add(
        self,
        command: base.AnyCommand,
        *,
        checks: Sequence[hooks_lib.Check] = (),
        hooks: Sequence[hooks_lib.Hook] = (),
        is_enabled: Callable[[int], bool] | None = None,
        tracker: hooks_lib.Tracker | None = None,
    ) -> Callable[[], None]:
        """Adds a command, a group or a right click.

        Args:
            command: An object, not a class.
            checks: They run before its own checks. A plugin has some.
            hooks: They run around its own hooks. A plugin has some.
            is_enabled: Says if it works in the server with this ID.
                Without it, it works everywhere.
            tracker: Gets to know about each use. A plugin has one.

        Returns:
            A function that removes it again. If someone uses it at that
            moment, this goes on. A second call does nothing.

        Raises:
            errors.CommandError: Something in it is wrong, or its name
                is taken.
        """
        if tracker is not None:
            hooks = (tracker.track, *hooks)
        return self._shelf.put(
            shelves.Placed(
                command=command,
                checks=checks,
                hooks=hooks,
                is_enabled=is_enabled,
                tracker=tracker,
            )
        )

    def payload(self) -> list[models.ApplicationCommand]:
        """Returns what `rest.set_commands` uploads.

        Upload only when it has changed, because Discord limits how many
        commands a bot can create in a day.

        Raises:
            errors.CommandError: A group has become too large, or got a
                command that does not fit.
        """
        found: list[models.ApplicationCommand] = []
        for placed in self._shelf.content:
            model = placed.command.to_model()
            if model is not None:
                # A group can grow after somebody added it.
                rules.check_size(placed.command.describe(), model)
                found.append(model)
        return found

    @override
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
        return sentences + super().list_missing()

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
        places: list[shelves.Placed] = []
        names: tuple[str, ...] = ()
        for word in words:
            placed = shelf.find((None, word))
            if placed is None or not isinstance(placed.command, groups.Group):
                break
            shelf = placed.command.shelf
            inside = _list_words(shelf)
            if not inside:
                break  # All of it is only for slash.
            places.append(placed)
            names = inside
        if not places:
            return None
        return finding.FoundGroup(names=names, **self._join(places))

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
            use,
            found,
            context,
            functools.partial(use.run, context),
            name=found.name,
        )

    async def handle(self, event: events.InteractionCreate) -> None:
        """Runs what someone used, or suggests what they could enter.

        It ignores buttons and forms.
        """
        kinds = models.InteractionType
        if event.type == kinds.APPLICATION_COMMAND:
            await self._use(event)
        elif event.type == kinds.APPLICATION_COMMAND_AUTOCOMPLETE:
            await self._suggest(event)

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
        except (reading.NotHereError, reading.NotCheckedError) as refusal:
            await self._supervisor.tell(context, str(refusal))
        except errors.BadValueError as refusal:
            _log.warning(
                "Discord has another form of %s than this bot. Upload the "
                "commands with app.upload_commands() or "
                "rest.set_commands(...).",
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
            use,
            found,
            context,
            functools.partial(use.run, context, target),
            name=found.name,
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
        context = suggesting.SuggestionContext(event, self._rest)
        async with found.track_suggestions(context):
            found.check_server(context)
            await found.check(context, is_use=False)
            use = found.command.prepare(self.shared)
            use.fill_in(reading.read_some(use.options, event.data))
            use.remember_context(context)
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
        places: list[shelves.Placed] = []
        for name in names:
            placed = shelf.find((kind, name))
            if placed is None:
                return None
            places.append(placed)
            command = placed.command
            if isinstance(command, groups.Group):
                shelf = command.shelf
            elif isinstance(command, base.RunnableCommand):
                return finding.FoundCommand(
                    command=command, **self._join(places)
                )
        return None

    def _join(self, places: Sequence[shelves.Placed]) -> dict[str, Any]:
        """Returns the fields of a `Found`, except what it is.

        Args:
            places: The groups from the outside, and then the command.
        """
        inside = [placed.command for placed in places]
        # `needs` and `guild_only` of all come before every other check.
        guards = [guard for each in inside for guard in each.list_guards()]
        checks, hooks = [*self._checks], [*self._hooks]
        for placed in places:
            checks += (*placed.checks, *placed.command.checks)
            hooks += (*placed.hooks, *placed.command.hooks)
        # Those of a plugin stand on the outermost one.
        switches = [each.is_enabled for each in places if each.is_enabled]
        trackers = [
            each.tracker for each in places if each.tracker is not None
        ]
        return {
            "path": tuple(command.name for command in inside),
            "is_nsfw": any(command.nsfw for command in inside),
            "checks": (*guards, *checks),
            "hooks": tuple(hooks),
            "is_enabled": next(iter(switches), None),
            "tracker": next(iter(trackers), None),
        }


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
