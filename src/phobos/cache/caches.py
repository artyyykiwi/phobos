"""The cache, as one listener."""

from collections.abc import Mapping, Sequence
from typing import Any, Final, override

from phobos import errors
from phobos import events
from phobos import listeners
from phobos import models
from phobos.cache import base
from phobos.cache import channels as channels_lib
from phobos.cache import guilds as guilds_lib
from phobos.cache import members as members_lib
from phobos.cache import messages as messages_lib

_ABOUT_GUILDS: Final[frozenset[type[events.Event]]] = frozenset(
    {events.Ready, events.GuildCreate, events.GuildDelete}
)


class Cache(listeners.Listener):
    """Knows the servers of the bot, and what you choose besides them.

    It only follows events, so it knows nothing before Discord tells it.
    That needs `Intents.GUILDS`, and for members and messages their own
    intents. Add it before your other listeners. Then they see what each
    event has changed.

    Nobody can change what is in it. An update puts a new object in the
    place of the old one. This happens as soon as the event comes, also
    while your loop waits for something. Then Python raises an error, so
    walk over a copy, as below.

    Example:
        memory = cache.Cache(members=True)
        dispatcher.add_listener(memory)
        ...
        memory.guilds[guild_id].name
        for guild in list(memory.guilds.values()):
            await greet(guild)
    """

    def __init__(
        self,
        *,
        channels: bool = True,
        roles: bool = True,
        threads: bool = True,
        members: bool = False,
        messages: int = 0,
    ) -> None:
        """Chooses what to keep. Members need by far the most memory.

        Args:
            channels: Whether to keep channels.
            roles: Whether to keep roles.
            threads: Whether to keep threads that are not archived.
            members: Whether to keep the people of each server.
            messages: How many of the newest messages to keep.

        Raises:
            ValueError: `messages` is not a possible number.
        """
        if isinstance(messages, bool) or messages < 0:
            raise ValueError(
                "`messages` says how many messages to keep, such as 1000, "
                f"or 0 for none. It is {messages}."
            )
        self._channels = channels_lib.Channels() if channels else None
        self._roles = guilds_lib.Roles() if roles else None
        self._threads = channels_lib.Threads() if threads else None
        self._members = members_lib.Members() if members else None
        self._messages = messages_lib.Messages(messages) if messages else None
        self._guilds = guilds_lib.Guilds(
            channels=self._channels, roles=self._roles
        )
        chosen: list[base.Table[Any] | None] = [
            self._channels,
            self._roles,
            self._threads,
            self._members,
            self._messages,
            self._guilds,  # It reads the tables above, so it is last.
        ]
        self._tables = [table for table in chosen if table is not None]

    @property
    def guilds(self) -> Mapping[int, models.Guild]:
        """Servers by ID, with their roles and channels if those are on.

        During an outage, a server stays here and is `unavailable`.
        Changes of its emojis and stickers come only with the intent
        `GUILD_EXPRESSIONS`.
        """
        return self._guilds.view

    @property
    def channels(self) -> Mapping[int, models.Channel]:
        """Channels by ID, without threads.

        `last_message_id` and `last_pin_timestamp` are only as new as
        the last change of the channel itself.

        Raises:
            errors.NotCachedError: They were not chosen.
        """
        return _view(self._channels, "channels=True")

    @property
    def roles(self) -> Mapping[int, models.Role]:
        """Roles by ID.

        Raises:
            errors.NotCachedError: They were not chosen.
        """
        return _view(self._roles, "roles=True")

    @property
    def threads(self) -> Mapping[int, models.Channel]:
        """Threads by ID, as long as they are not archived.

        A private thread is gone when the bot is removed from it. The
        numbers of messages are only as new as the last change of the
        thread itself.

        Raises:
            errors.NotCachedError: They were not chosen.
        """
        return _view(self._threads, "threads=True")

    @property
    def members(self) -> Mapping[int, Mapping[int, models.Member]]:
        """The people of each server: `members[guild_id][user_id]`.

        Discord does not list everyone by itself. Of a big server, only
        the bot and people in voice channels are here at the start. Call
        `request_guild_members` of the gateway to add the others. Do so
        after each `events.GuildCreate`. It also comes after an outage
        and with a new session, and then the others are forgotten,
        because they may have left meanwhile.

        Raises:
            errors.NotCachedError: They were not chosen.
        """
        return _view(self._members, "members=True")

    @property
    def messages(self) -> Mapping[int, messages_lib.SeenMessage]:
        """The newest messages by ID, oldest first.

        When a channel is deleted, those in its threads stay until newer
        ones push them out. Later reactions and votes do not change a
        message here.

        Raises:
            errors.NotCachedError: They were not chosen.
        """
        return _view(self._messages, "messages=1000")

    def feed(self, event: events.Event) -> None:
        """Learns from one event, in a loop without a dispatcher."""
        if isinstance(event, events.GuildCreate) and event.unavailable:
            # This is an outage too. Everything but the ID is missing.
            event = events.GuildDelete(id=event.id, unavailable=True)
        for table in self._tables:
            table.feed(event)

    @override
    def provide_handlers(self) -> Sequence[listeners.Subscription]:
        """Returns a handler for each event that this cache needs."""
        kinds = _ABOUT_GUILDS.union(*(table.hears for table in self._tables))
        return [
            *super().provide_handlers(),
            *((kind, self._hear) for kind in kinds),
        ]

    async def _hear(self, event: events.Event) -> None:
        """Takes an event from a dispatcher."""
        self.feed(event)


def _view[T](table: base.Table[T] | None, choice: str) -> Mapping[int, T]:
    """Returns what people may see of a table, if there is one."""
    if table is None:
        raise errors.NotCachedError(
            "This cache does not keep that. Make it with "
            f"cache.Cache({choice})."
        )
    return table.view
