"""Finds mistakes that would show up only much later."""

from collections.abc import Iterator, Mapping
import logging

from phobos import commands as commands_lib
from phobos import components as components_lib
from phobos import errors
from phobos import events
from phobos import intents as intents_lib
from phobos import listeners

_log = logging.getLogger(__name__)


class StartCheck:
    """Looks at everything in a bot before it connects."""

    def __init__(
        self,
        *,
        dispatcher: listeners.Dispatcher,
        commands: commands_lib.CommandRegistry,
        components: components_lib.ComponentRegistry,
        intents: intents_lib.Intents,
        has_prefix: bool,
    ) -> None:
        """Remembers where to look.

        Args:
            dispatcher: Every handler is there.
            commands: Every command is there.
            components: Every button, menu and form is there.
            intents: What Discord will send.
            has_prefix: Whether people can write commands in chat.
        """
        self._dispatcher = dispatcher
        self._commands = commands
        self._components = components
        self._intents = intents
        self._has_prefix = has_prefix
        self._is_empty = True
        self._is_watching = False
        self._known: list[str] = []
        """The mistakes that the log has already."""

    def check(self, *, is_prepared: bool = True) -> None:
        """Refuses a bot that would not work.

        Args:
            is_prepared: Whether everything is there. If a function
                prepares the bot later, it may still share values. So
                before that, a missing one is no mistake.

        Raises:
            errors.StartError: It names every mistake.
        """
        if problems := self._list_problems(is_prepared=is_prepared):
            raise errors.StartError(problems)

    def passes(self, *, is_prepared: bool) -> bool:
        """Whether `check` would find nothing now. See there."""
        return not self._list_problems(is_prepared=is_prepared)

    def look(self) -> None:
        """Call this after the bot has got or lost something.

        After `watch`, it logs mistakes, because it is too late to
        refuse them.
        """
        self._is_empty = False
        if not self._is_watching:
            return
        problems = self._list_problems()
        for problem in problems:
            if problem not in self._known:
                _log.error("%s", problem)
        self._known = problems

    def watch(self) -> None:
        """Lets `look` log mistakes from now on. The bot runs."""
        self._is_watching = True

    def warn(self) -> None:
        """Logs what works less well than people may think."""
        wanted = intents_lib.Intents
        if self._is_empty:
            _log.warning(
                "This bot has nothing to do. Write app.run() below all "
                "handlers and commands, as the last line"
            )
        if self._has_prefix and wanted.MESSAGE_CONTENT not in self._intents:
            _log.warning(
                "Without the intent MESSAGE_CONTENT, a command with the "
                "prefix works only in direct messages. In a server, people "
                "have to mention the bot instead. %s",
                _advise(wanted.MESSAGE_CONTENT),
            )
        for handler in self._dispatcher.handlers:
            kind = handler.event_type
            if _is_only_for_webhooks(kind):
                _log.warning(
                    "%s hears %s only with an endpoint.WebhookEventEndpoint, "
                    "because Discord does not send it to a gateway",
                    handler.name,
                    kind.__name__,
                )
            is_about_members = kind in {
                events.GuildMemberUpdate,
                events.MemberEvent,
            }
            if is_about_members and wanted.GUILD_MEMBERS not in self._intents:
                _log.warning(
                    "Without the intent GUILD_MEMBERS, %s hears %s only for "
                    "the bot itself. %s",
                    handler.name,
                    kind.__name__,
                    _advise(wanted.GUILD_MEMBERS),
                )

    def _list_problems(self, *, is_prepared: bool = True) -> list[str]:
        """Returns one sentence for each mistake. See `check`."""
        problems = [*self._find_deaf(), *self._find_broken()]
        if is_prepared:
            problems += self._list_missing()
        return [*dict.fromkeys(problems)]

    def _find_deaf(self) -> Iterator[str]:
        """Yields a sentence for each handler that nothing can reach."""
        for handler in self._dispatcher.handlers:
            needed = _find_intents(handler.event_type)
            if needed and not needed & self._intents:
                yield (
                    f"{handler.name} would never hear "
                    f"{handler.event_type.__name__}. {_advise(needed)}"
                )

    def _list_missing(self) -> list[str]:
        """Returns a sentence for each value that nobody shared."""
        return [
            *self._commands.list_missing(),
            *self._components.list_missing(),
            *self._dispatcher.list_missing(),
        ]

    def _find_broken(self) -> Iterator[str]:
        """Yields a sentence if Discord would refuse the commands."""
        try:
            self._commands.payload()
        except errors.CommandError as error:
            yield str(error)


def _find_intents(kind: type[events.Event]) -> intents_lib.Intents:
    """Returns the intents that bring an event or a group of events.

    None are needed for an event of your own, and for a group with an
    event that always comes.
    """
    found = intents_lib.Intents(0)
    for name, each in events.KINDS.items():
        if issubclass(each, kind):
            bringing = intents_lib.find_intents(name)
            if not bringing:
                return bringing
            found |= bringing
    return found


def _is_only_for_webhooks(kind: type[events.Event]) -> bool:
    """Whether no gateway brings this event or this group of events."""

    def is_in(kinds: Mapping[str, type[events.Event]]) -> bool:
        return any(issubclass(each, kind) for each in kinds.values())

    return is_in(events.WEBHOOK_KINDS) and not is_in(events.KINDS)


def _advise(needed: intents_lib.Intents) -> str:
    """Says how to get one of these intents."""
    names = " or ".join(f"intents.Intents.{each.name}" for each in needed)
    if needed in intents_lib.PRIVILEGED:
        return (
            f"Write intents=intents.UNPRIVILEGED | {names}, and turn it on in "
            "Discord's developer portal."
        )
    return f"Add {names} to the intents of the bot."
