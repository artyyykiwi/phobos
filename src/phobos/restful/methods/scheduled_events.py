"""The calls about planned events."""

from collections.abc import AsyncGenerator, Sequence
import datetime

import msgspec

from phobos import models
from phobos.restful import base
from phobos.restful import pages
from phobos.restful import values


class ScheduledEventMethods(base.Caller):
    """The calls about planned events."""

    async def list_scheduled_events_for_guild(
        self,
        guild_id: int,
        *,
        with_user_count: values.Maybe[bool] = msgspec.UNSET,
    ) -> list[models.GuildScheduledEvent]:
        """Returns the planned events of a server.

        Events in a channel that the bot cannot see are missing.

        Args:
            guild_id: The server.
            with_user_count: Whether to tell how many people want to
                hear about each.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/guilds/{guild_id:d}/scheduled-events",
                query=values.given(with_user_count=with_user_count),
            ),
            list[models.GuildScheduledEvent],
        )

    async def get_guild_scheduled_event(
        self,
        guild_id: int,
        event_id: int,
        *,
        with_user_count: values.Maybe[bool] = msgspec.UNSET,
    ) -> models.GuildScheduledEvent:
        """Returns one planned event.

        Args:
            guild_id: The server.
            event_id: The planned event.
            with_user_count: Whether to tell how many people want to
                hear about it.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/guilds/{guild_id:d}/scheduled-events/{event_id:d}",
                query=values.given(with_user_count=with_user_count),
            ),
            models.GuildScheduledEvent,
        )

    async def create_guild_scheduled_event(
        self,
        guild_id: int,
        *,
        name: str,
        entity_type: models.GuildScheduledEventEntityType,
        scheduled_start_time: datetime.datetime,
        privacy_level: models.GuildScheduledEventPrivacyLevel,
        channel_id: values.Maybe[int] = msgspec.UNSET,
        entity_metadata: values.Maybe[
            models.GuildScheduledEventEntityMetadata
        ] = msgspec.UNSET,
        scheduled_end_time: values.Maybe[datetime.datetime] = msgspec.UNSET,
        description: values.Maybe[str] = msgspec.UNSET,
        image: values.Maybe[bytes] = msgspec.UNSET,
        recurrence_rule: values.Maybe[models.RecurrenceRule] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.GuildScheduledEvent:
        """Plans an event. A server can have 100 of them.

        In a call, the bot also needs VIEW_CHANNEL and CONNECT there. On
        a stage it needs MANAGE_CHANNELS, MUTE_MEMBERS and MOVE_MEMBERS.

        The bot needs the permission CREATE_EVENTS.

        Args:
            guild_id: The server.
            name: Up to 100 characters.
            entity_type: Whether it is on a stage, in a call or
                somewhere else.
            scheduled_start_time: When it starts.
            privacy_level: Who can see it. There is only `GUILD_ONLY`.
            channel_id: The stage or the call. `EXTERNAL` has none.
            entity_metadata: The place. Only `EXTERNAL` has one, and it
                must.
            scheduled_end_time: When it ends. `EXTERNAL` must have this.
            description: What happens there, up to 1,000 characters.
            image: The bytes of a wide picture.
            recurrence_rule: How it comes back, such as every week.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "POST",
                f"/guilds/{guild_id:d}/scheduled-events",
                json=values.given(
                    name=name,
                    entity_type=entity_type,
                    scheduled_start_time=scheduled_start_time,
                    privacy_level=privacy_level,
                    channel_id=values.snowflake(channel_id),
                    entity_metadata=entity_metadata,
                    scheduled_end_time=scheduled_end_time,
                    description=description,
                    image=values.picture(image),
                    recurrence_rule=recurrence_rule,
                ),
                reason=reason,
            ),
            models.GuildScheduledEvent,
        )

    async def modify_guild_scheduled_event(
        self,
        guild_id: int,
        event_id: int,
        *,
        status: values.Maybe[models.GuildScheduledEventStatus] = msgspec.UNSET,
        name: values.Maybe[str] = msgspec.UNSET,
        entity_type: values.Maybe[
            models.GuildScheduledEventEntityType
        ] = msgspec.UNSET,
        scheduled_start_time: values.Maybe[datetime.datetime] = msgspec.UNSET,
        scheduled_end_time: values.Maybe[datetime.datetime] = msgspec.UNSET,
        privacy_level: values.Maybe[
            models.GuildScheduledEventPrivacyLevel
        ] = msgspec.UNSET,
        channel_id: values.Maybe[int | None] = msgspec.UNSET,
        entity_metadata: values.Maybe[
            models.GuildScheduledEventEntityMetadata | None
        ] = msgspec.UNSET,
        description: values.Maybe[str | None] = msgspec.UNSET,
        image: values.Maybe[bytes] = msgspec.UNSET,
        recurrence_rule: values.Maybe[
            models.RecurrenceRule | None
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.GuildScheduledEvent:
        """Changes a planned event. With `status`, it starts or ends.

        The bot needs the permission MANAGE_EVENTS. For an event that it
        planned itself, CREATE_EVENTS is enough. In a call, it also
        needs VIEW_CHANNEL and CONNECT there. On a stage it needs
        MANAGE_CHANNELS, MUTE_MEMBERS and MOVE_MEMBERS.

        Args:
            guild_id: The server.
            event_id: The planned event.
            status: `ACTIVE` starts it, `COMPLETED` ends it, and
                `CANCELED` calls it off.
            name: Up to 100 characters.
            entity_type: Where it is. A change to `EXTERNAL` needs None
                as `channel_id`, a place and an end.
            scheduled_start_time: When it starts.
            scheduled_end_time: When it ends.
            privacy_level: Who can see it. There is only `GUILD_ONLY`.
            channel_id: The stage or the call. `EXTERNAL` has none.
            entity_metadata: The place, for `EXTERNAL`.
            description: What happens there, up to 1,000 characters.
            image: The bytes of a wide picture.
            recurrence_rule: How it comes back. With None, it happens
                only once.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "PATCH",
                f"/guilds/{guild_id:d}/scheduled-events/{event_id:d}",
                json=values.given(
                    status=status,
                    name=name,
                    entity_type=entity_type,
                    scheduled_start_time=scheduled_start_time,
                    scheduled_end_time=scheduled_end_time,
                    privacy_level=privacy_level,
                    channel_id=values.snowflake(channel_id),
                    entity_metadata=entity_metadata,
                    description=description,
                    image=values.picture(image),
                    recurrence_rule=recurrence_rule,
                ),
                reason=reason,
            ),
            models.GuildScheduledEvent,
        )

    async def delete_guild_scheduled_event(
        self, guild_id: int, event_id: int
    ) -> None:
        """Deletes a planned event for good.

        The bot needs the permission MANAGE_EVENTS. For an event that it
        planned itself, CREATE_EVENTS is enough. In a call, it also
        needs VIEW_CHANNEL and CONNECT there. On a stage it needs
        MANAGE_CHANNELS, MUTE_MEMBERS and MOVE_MEMBERS.
        """
        await self.request(
            "DELETE", f"/guilds/{guild_id:d}/scheduled-events/{event_id:d}"
        )

    async def get_guild_scheduled_event_users(
        self,
        guild_id: int,
        event_id: int,
        *,
        with_member: values.Maybe[bool] = msgspec.UNSET,
        before: values.Maybe[int] = msgspec.UNSET,
        after: values.Maybe[int] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> list[models.GuildScheduledEventUser]:
        """Returns who wants to hear about a planned event.

        Args:
            guild_id: The server.
            event_id: The planned event.
            with_member: Whether to tell who they are in the server too.
            before: Only people with a smaller ID than this one.
            after: Only people with a larger ID than this one. With
                `before`, this does nothing.
            limit: How many, up to 100, which is also the number without
                this.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/guilds/{guild_id:d}/scheduled-events/{event_id:d}/users",
                query=values.given(
                    with_member=with_member,
                    before=before,
                    after=after,
                    limit=limit,
                ),
            ),
            list[models.GuildScheduledEventUser],
        )

    def guild_scheduled_event_users(
        self,
        guild_id: int,
        event_id: int,
        *,
        with_member: values.Maybe[bool] = msgspec.UNSET,
        most: int | None = None,
    ) -> AsyncGenerator[models.GuildScheduledEventUser]:
        """Reads everyone who wants to hear about a planned event.

        Args:
            guild_id: The server.
            event_id: The planned event.
            with_member: Whether to tell who they are in the server too.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda after, limit: self.get_guild_scheduled_event_users(
                guild_id,
                event_id,
                with_member=with_member,
                after=after,
                limit=limit,
            ),
            lambda page: page,
            lambda user: user.user_id,
            size=100,
            most=most,
            start=0,
        )

    async def count_guild_scheduled_event_users(
        self,
        guild_id: int,
        event_id: int,
        *,
        guild_scheduled_event_exception_ids: values.Maybe[
            Sequence[int]
        ] = msgspec.UNSET,
    ) -> models.GuildScheduledEventUserCount:
        """Counts who wants to hear about a planned event.

        Discord does not explain this call in its documentation yet.

        Args:
            guild_id: The server.
            event_id: The planned event.
            guild_scheduled_event_exception_ids: Count for these single
                dates too, up to 10.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/guilds/{guild_id:d}/scheduled-events/{event_id:d}"
                "/users/counts",
                query=values.given(
                    guild_scheduled_event_exception_ids=guild_scheduled_event_exception_ids
                ),
            ),
            models.GuildScheduledEventUserCount,
        )

    async def create_guild_scheduled_event_exception(
        self,
        guild_id: int,
        event_id: int,
        *,
        original_scheduled_start_time: datetime.datetime,
        scheduled_start_time: values.Maybe[
            datetime.datetime | None
        ] = msgspec.UNSET,
        scheduled_end_time: values.Maybe[
            datetime.datetime | None
        ] = msgspec.UNSET,
        is_canceled: values.Maybe[bool | None] = msgspec.UNSET,
    ) -> models.GuildScheduledEventException:
        """Changes or cancels one date of a repeated event.

        Discord does not explain this call in its documentation yet.

        Args:
            guild_id: The server.
            event_id: The planned event.
            original_scheduled_start_time: Which date: when it would
                start without a change.
            scheduled_start_time: When it starts instead.
            scheduled_end_time: When it ends instead.
            is_canceled: Whether it does not happen.
        """
        return models.decode(
            await self.request(
                "POST",
                f"/guilds/{guild_id:d}/scheduled-events/{event_id:d}"
                "/exceptions",
                json=values.given(
                    original_scheduled_start_time=original_scheduled_start_time,
                    scheduled_start_time=scheduled_start_time,
                    scheduled_end_time=scheduled_end_time,
                    is_canceled=is_canceled,
                ),
            ),
            models.GuildScheduledEventException,
        )

    async def update_guild_scheduled_event_exception(
        self,
        guild_id: int,
        event_id: int,
        exception_id: int,
        *,
        scheduled_start_time: values.Maybe[
            datetime.datetime | None
        ] = msgspec.UNSET,
        scheduled_end_time: values.Maybe[
            datetime.datetime | None
        ] = msgspec.UNSET,
        is_canceled: values.Maybe[bool | None] = msgspec.UNSET,
    ) -> models.GuildScheduledEventException:
        """Changes one date of a repeated event once more.

        Discord does not explain this call in its documentation yet.

        Args:
            guild_id: The server.
            event_id: The planned event.
            exception_id: The changed date.
            scheduled_start_time: When it starts instead.
            scheduled_end_time: When it ends instead.
            is_canceled: Whether it does not happen.
        """
        return models.decode(
            await self.request(
                "PATCH",
                f"/guilds/{guild_id:d}/scheduled-events/{event_id:d}"
                f"/exceptions/{exception_id:d}",
                json=values.given(
                    scheduled_start_time=scheduled_start_time,
                    scheduled_end_time=scheduled_end_time,
                    is_canceled=is_canceled,
                ),
            ),
            models.GuildScheduledEventException,
        )

    async def delete_guild_scheduled_event_exception(
        self, guild_id: int, event_id: int, exception_id: int
    ) -> None:
        """Makes one date of a repeated event like the others again.

        Discord does not explain this call in its documentation yet.
        """
        await self.request(
            "DELETE",
            f"/guilds/{guild_id:d}/scheduled-events/{event_id:d}"
            f"/exceptions/{exception_id:d}",
        )

    async def list_guild_scheduled_event_exception_users(
        self,
        guild_id: int,
        event_id: int,
        exception_id: int,
        *,
        with_member: values.Maybe[bool] = msgspec.UNSET,
        before: values.Maybe[int] = msgspec.UNSET,
        after: values.Maybe[int] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> list[models.GuildScheduledEventUser]:
        """Returns who wants to hear about one date of an event.

        Discord does not explain this call in its documentation yet.

        Args:
            guild_id: The server.
            event_id: The planned event.
            exception_id: The changed date.
            with_member: Whether to tell who they are in the server too.
            before: Only people with a smaller ID than this one.
            after: Only people with a larger ID than this one.
            limit: How many, up to 100.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/guilds/{guild_id:d}/scheduled-events/{event_id:d}"
                f"/{exception_id:d}/users",
                query=values.given(
                    with_member=with_member,
                    before=before,
                    after=after,
                    limit=limit,
                ),
            ),
            list[models.GuildScheduledEventUser],
        )
