"""The cache, as one listener."""

from collections.abc import Callable, Mapping, Sequence
import contextlib
from typing import Any, Final, Never, overload, override

from phobos import errors
from phobos import events
from phobos import listeners
from phobos import models
from phobos.cache import base
from phobos.cache import channels as channels_lib
from phobos.cache import guilds as guilds_lib
from phobos.cache import members as members_lib
from phobos.cache import messages as messages_lib
from phobos.cache import past as past_lib
from phobos.cache import voice_states as voice_states_lib

_ABOUT_GUILDS: Final[frozenset[type[events.Event]]] = frozenset(
    {events.Ready, events.GuildCreate, events.GuildDelete}
)


class Cache(listeners.Listener):
    """Knows the servers of the bot, and what you choose besides them.

    It only follows events, so it knows nothing before Discord tells it.
    That needs `Intents.GUILDS`, and for members, messages and voice
    states their own intents.

    A bot gets it as `bot.Bot(cache=...)`. Then every handler sees what
    its event has changed, and `before` says how it was. With a
    `Dispatcher` alone, add it before your other listeners.

    Nobody can change what is in it. An update puts a new object in the
    place of the old one. This happens as soon as the event comes, also
    while your loop waits for something. Then Python raises an error, so
    walk over a copy, as below.

    Example:
        app = bot.Bot(cache=cache.Cache(messages=1000))
        ...
        app.cache.guilds[guild_id].name
        for guild in list(app.cache.guilds.values()):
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
        voice_states: bool = False,
    ) -> None:
        """Chooses what to keep. Members need by far the most memory.

        Args:
            channels: Whether to keep channels.
            roles: Whether to keep roles.
            threads: Whether to keep threads that are not archived.
            members: Whether to keep the people of each server.
            messages: How many of the newest messages to keep.
            voice_states: Whether to keep who is in a voice channel.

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
        # Not `_voice_states`, because an older subclass had to count
        # them itself, and may have called that so.
        self._people_in_voice = (
            voice_states_lib.VoiceStates() if voice_states else None
        )
        self._guilds = guilds_lib.Guilds(
            channels=self._channels, roles=self._roles
        )
        chosen: list[base.Table[Any] | None] = [
            self._channels,
            self._roles,
            self._threads,
            self._members,
            self._messages,
            self._people_in_voice,
            self._guilds,  # It reads the tables above, so it is last.
        ]
        self._tables = [table for table in chosen if table is not None]
        self._things_before = past_lib.Past()
        self._hears_events = False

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
        the bot and people in voice channels are here at the start. A
        `bot.Bot` with this cache asks for the others by itself, and
        they come some time after `bot.Started`.

        Without a bot, call `request_guild_members` of the gateway. Do
        so after each `events.GuildCreate`. It also comes after an
        outage and with a new session, and then the others are
        forgotten, because they may have left meanwhile.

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

    @property
    def voice_states(self) -> Mapping[int, Mapping[int, models.VoiceState]]:
        """Who is in a voice channel: `voice_states[guild_id][user_id]`.

        A server without anybody in a channel is here too, and empty.
        `member` is None for people who were in the channel before the
        bot came.

        Example:
            states = app.cache.voice_states[guild_id].values()
            here = [each for each in states if each.channel_id == room]

        Raises:
            errors.NotCachedError: They were not chosen.
        """
        if "voice_states" in vars(self):
            own: Mapping[int, Mapping[int, models.VoiceState]] = vars(self)[
                "voice_states"
            ]
            return own
        return _view(self._people_in_voice, "voice_states=True")

    @voice_states.setter
    def voice_states(self, value: Never) -> None:
        # A subclass from before 0.0.4 may have its own attribute.
        if type(self) is Cache:
            raise AttributeError(
                "voice_states only tells you something, so it cannot change."
            )
        vars(self)["voice_states"] = value

    # A type checker reads these from top to bottom. An event that says
    # nothing about before is in none of them.
    @overload
    def before(
        self, event: events.MessageUpdate | events.MessageDelete, /
    ) -> messages_lib.SeenMessage | None: ...
    @overload
    def before(
        self, event: events.MessageDeleteBulk, /
    ) -> tuple[messages_lib.SeenMessage, ...]: ...
    @overload
    def before(
        self, event: events.GuildMemberUpdate | events.GuildMemberRemove, /
    ) -> models.Member | None: ...
    @overload
    def before(
        self, event: events.GuildRoleUpdate | events.GuildRoleDelete, /
    ) -> models.Role | None: ...
    @overload
    def before(
        self,
        event: events.ChannelUpdate
        | events.ChannelDelete
        | events.ThreadUpdate
        | events.ThreadDelete,
        /,
    ) -> models.Channel | None: ...
    @overload
    def before(
        self, event: events.VoiceStateUpdate, /
    ) -> models.VoiceState | None: ...
    @overload
    def before(
        self,
        event: events.GuildUpdate
        | events.GuildDelete
        | events.GuildEmojisUpdate
        | events.GuildStickersUpdate,
        /,
    ) -> models.Guild | None: ...
    def before(self, event: events.Event, /) -> object:
        """Returns what was there before an event has changed it.

        It works in every handler of the event, in any order and also
        after an `await`. The cache keeps the old state only as long as
        somebody has the event. So a deleted message is gone for good
        when its last handler has ended.

        Example:
            @app.listen
            async def note(event: events.MessageDelete) -> None:
                old = app.cache.before(event)
                if old is not None:
                    print("Gone:", old.content)

        Args:
            event: The one that your handler got, and no copy of it. It
                must change or delete something.

        Returns:
            The old message, member, role, channel, voice state or
            server. None if the cache did not know it. For
            `MessageDeleteBulk`, all the messages that it knew.

        Raises:
            errors.NotCachedError: This kind was not chosen, or nobody
                can know it, because the cache hears no events or the
                message came from the cache itself.
            ValueError: This event changes nothing that was there.
        """
        if type(event) not in _CHANGES:
            names = ", ".join(sorted(kind.__name__ for kind in _CHANGES))
            raise ValueError(
                f"before() cannot tell anything about {type(event).__name__}. "
                "Give it the event of your handler, if that changes or "
                f"deletes something: {names}."
            )
        # A handler that comes before the cache looks too early. Then
        # nothing has changed yet, and the old one still stands there.
        thing = self._things_before.find(event, self._find_known(event))
        if not self._hears_events:
            raise errors.NotCachedError(
                "This cache hears no events, so it knows nothing. Write "
                "bot.Bot(cache=...), or give it to add_listener."
            )
        if thing is past_lib.UNKNOWN:
            raise errors.NotCachedError(
                f"This {type(event).__name__} comes from the cache, and "
                "nobody knows what was there before it. Give before() the "
                "event that your handler got."
            )
        return thing

    def feed(self, event: events.Event) -> None:
        """Learns from one event, in a loop without a dispatcher."""
        self._hears_events = True
        if type(event) in _CHANGES:
            # Nothing at all is kept for what is turned off.
            with contextlib.suppress(errors.NotCachedError):
                self._things_before.keep(event, self._find_known(event))
        if isinstance(event, events.GuildCreate) and event.unavailable:
            # This is an outage too. Everything but the ID is missing.
            event = events.GuildDelete(id=event.id, unavailable=True)
        elif isinstance(event, events.MessageUpdate):
            # This copy stays here. With the event itself, everything
            # that was ever before it would stay too.
            event = models.replace(event)
            self._things_before.keep(event, past_lib.UNKNOWN)
        for table in self._tables:
            table.feed(event)

    @override
    def provide_handlers(self) -> Sequence[listeners.Subscription]:
        """Returns a handler for each event that this cache needs."""
        self._hears_events = True  # From now on, or soon.
        kinds = _ABOUT_GUILDS.union(*(table.hears for table in self._tables))
        return [
            *super().provide_handlers(),
            *((kind, self._hear) for kind in kinds),
        ]

    def _find_known(self, event: events.Event) -> object | None:
        """Returns what an event is about, as it is here now."""
        if isinstance(event, events.VoiceStateUpdate):
            # Not `self.voice_states`, which an older subclass may have
            # for something of its own.
            servers = _view(self._people_in_voice, "voice_states=True")
            return servers.get(event.guild_id or 0, {}).get(event.user_id)
        return _LOOK_UPS[type(event)](self, event)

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


def _find_messages(
    memory: Cache, event: events.MessageDeleteBulk
) -> tuple[messages_lib.SeenMessage, ...]:
    """Returns those of the deleted messages that are here."""
    kept = memory.messages
    return tuple(kept[each] for each in event.ids if each in kept)


def _find_member(
    memory: Cache, event: events.GuildMemberUpdate | events.GuildMemberRemove
) -> models.Member | None:
    """Returns the person as they are here now."""
    people = memory.members.get(event.guild_id, {})
    return people.get(event.user.id) if event.user else None


_LOOK_UPS: Final[
    Mapping[type[events.Event], Callable[[Cache, Any], object | None]]
] = {
    events.ChannelDelete: lambda memory, event: memory.channels.get(event.id),
    events.ChannelUpdate: lambda memory, event: memory.channels.get(event.id),
    events.GuildDelete: lambda memory, event: memory.guilds.get(event.id),
    events.GuildEmojisUpdate: (
        lambda memory, event: memory.guilds.get(event.guild_id)
    ),
    events.GuildMemberRemove: _find_member,
    events.GuildMemberUpdate: _find_member,
    events.GuildRoleDelete: (
        lambda memory, event: memory.roles.get(event.role_id)
    ),
    events.GuildRoleUpdate: (
        lambda memory, event: memory.roles.get(event.role.id)
    ),
    events.GuildStickersUpdate: (
        lambda memory, event: memory.guilds.get(event.guild_id)
    ),
    events.GuildUpdate: lambda memory, event: memory.guilds.get(event.id),
    events.MessageDelete: lambda memory, event: memory.messages.get(event.id),
    events.MessageDeleteBulk: _find_messages,
    events.MessageUpdate: lambda memory, event: memory.messages.get(event.id),
    events.ThreadDelete: lambda memory, event: memory.threads.get(event.id),
    events.ThreadUpdate: lambda memory, event: memory.threads.get(event.id),
}
"""How to find what an event is about, for each event that changes or
deletes something. `Cache` itself does it for `VoiceStateUpdate`.
"""

_CHANGES: Final[frozenset[type[events.Event]]] = frozenset(
    {*_LOOK_UPS, events.VoiceStateUpdate}
)
"""The events that have a before."""
