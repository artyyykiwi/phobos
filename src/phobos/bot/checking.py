"""Finds mistakes that would show up only much later."""

from collections.abc import Iterator, Mapping
import logging

from phobos import cache as cache_lib
from phobos import commands as commands_lib
from phobos import components as components_lib
from phobos import errors
from phobos import events
from phobos import intents as intents_lib
from phobos import listeners
from phobos import plugins as plugins_lib
from phobos.bot import timers as timers_lib

_log = logging.getLogger(__name__)


class StartCheck:
    """Looks at everything in a bot before it connects."""

    def __init__(
        self,
        *,
        dispatcher: listeners.Dispatcher,
        commands: commands_lib.CommandRegistry,
        components: components_lib.ComponentRegistry,
        timers: timers_lib.Timers,
        plugins: plugins_lib.PluginManager,
        intents: intents_lib.Intents,
        has_prefix: bool,
        cache: cache_lib.Cache | None,
    ) -> None:
        """Remembers where to look.

        Args:
            dispatcher: Every handler is there.
            commands: Every command is there.
            components: Every button, menu and form is there.
            timers: The timers of the bot itself.
            plugins: It knows the timers of the plugins.
            intents: What Discord will send.
            has_prefix: Whether people can write commands in chat.
            cache: What the bot remembers.
        """
        self._dispatcher = dispatcher
        self._commands = commands
        self._components = components
        self._timers = timers
        self._plugins = plugins
        self._intents = intents
        self._has_prefix = has_prefix
        self._caches = [] if cache is None else [cache]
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

    def check_waiting(self, name: str, kind: type[events.Event]) -> None:
        """Refuses to wait for an event that never comes.

        Args:
            name: What waits, such as `wait_for`.
            kind: The event, or a group of events.

        Raises:
            ValueError: The intents of the bot do not bring it.
        """
        # What is no event at all gets its error from the dispatcher.
        if _is_event_class(kind) and (
            problem := self._explain_silence(name, kind)
        ):
            raise ValueError(problem)

    def add_cache(self, cache: cache_lib.Cache) -> None:
        """Lets `warn` look at one that the bot feeds as a listener."""
        self._caches.append(cache)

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
                advise(wanted.MESSAGE_CONTENT),
            )
        if wanted.MESSAGE_CONTENT not in self._intents and any(
            map(_keeps_messages, self._caches)
        ):
            _log.warning(
                "Without the intent MESSAGE_CONTENT, the cache keeps the "
                "messages of servers without their text. %s",
                advise(wanted.MESSAGE_CONTENT),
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
                    advise(wanted.GUILD_MEMBERS),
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
            if problem := self._explain_silence(
                handler.name, handler.event_type
            ):
                yield problem

    def _explain_silence(self, name: str, kind: type[events.Event]) -> str:
        """Says why an event never comes. Nothing if it can come."""
        needed = _find_intents(kind)
        if not needed or needed & self._intents:
            return ""
        return f"{name} would never hear {kind.__name__}. {advise(needed)}"

    def _list_missing(self) -> list[str]:
        """Returns a sentence for each value that nobody shared."""
        return [
            *self._commands.list_missing(),
            *self._components.list_missing(),
            *self._dispatcher.list_missing(),
            *self._timers.list_missing(),
            *self._plugins.list_missing(),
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


def _is_event_class(value: object) -> bool:
    """Whether this is an event. Type checkers can miss a mistake."""
    return isinstance(value, type) and issubclass(value, events.Event)


def _keeps_messages(cache: cache_lib.Cache) -> bool:
    """Whether a cache was told to keep messages."""
    try:
        _ = cache.messages
    except errors.NotCachedError:
        return False
    return True


def advise(needed: intents_lib.Intents) -> str:
    """Says how to get one of these intents."""
    names = " or ".join(f"intents.Intents.{each.name}" for each in needed)
    if needed in intents_lib.PRIVILEGED:
        return (
            f"Write intents=intents.UNPRIVILEGED | {names}, and turn it on in "
            "Discord's developer portal."
        )
    return f"Add {names} to the intents of the bot."
