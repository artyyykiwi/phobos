"""What a bot can do with a planned event."""

from __future__ import annotations

from collections.abc import AsyncGenerator
import datetime
from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import snowflakes

if TYPE_CHECKING:
    from phobos.models.guilds import schedules
    from phobos.models.sending import inputs


class GuildScheduledEventActions(connected.Connected):
    """The methods of a planned event."""

    __slots__ = ()

    id: snowflakes.Snowflake

    async def edit(
        self,
        *,
        status: inputs.Maybe[
            schedules.GuildScheduledEventStatus
        ] = msgspec.UNSET,
        name: inputs.Maybe[str] = msgspec.UNSET,
        entity_type: inputs.Maybe[
            schedules.GuildScheduledEventEntityType
        ] = msgspec.UNSET,
        scheduled_start_time: inputs.Maybe[datetime.datetime] = msgspec.UNSET,
        scheduled_end_time: inputs.Maybe[datetime.datetime] = msgspec.UNSET,
        privacy_level: inputs.Maybe[
            schedules.GuildScheduledEventPrivacyLevel
        ] = msgspec.UNSET,
        channel_id: inputs.Maybe[int | None] = msgspec.UNSET,
        entity_metadata: inputs.Maybe[
            schedules.GuildScheduledEventEntityMetadata | None
        ] = msgspec.UNSET,
        description: inputs.Maybe[str | None] = msgspec.UNSET,
        image: inputs.Maybe[bytes] = msgspec.UNSET,
        recurrence_rule: inputs.Maybe[
            schedules.RecurrenceRule | None
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> schedules.GuildScheduledEvent:
        """Changes this planned event. With `status`, it starts or ends.

        The bot needs the permission MANAGE_EVENTS. For an event that it
        planned itself, CREATE_EVENTS is enough. In a call, it also
        needs VIEW_CHANNEL and CONNECT there. On a stage it needs
        MANAGE_CHANNELS, MUTE_MEMBERS and MOVE_MEMBERS.

        Args:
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
        return await self._client.modify_guild_scheduled_event(
            self._server,
            self.id,
            status=status,
            name=name,
            entity_type=entity_type,
            scheduled_start_time=scheduled_start_time,
            scheduled_end_time=scheduled_end_time,
            privacy_level=privacy_level,
            channel_id=channel_id,
            entity_metadata=entity_metadata,
            description=description,
            image=image,
            recurrence_rule=recurrence_rule,
            reason=reason,
        )

    async def delete(self) -> None:
        """Deletes this planned event for good.

        The bot needs the permission MANAGE_EVENTS. For an event that it
        planned itself, CREATE_EVENTS is enough. In a call, it also
        needs VIEW_CHANNEL and CONNECT there. On a stage it needs
        MANAGE_CHANNELS, MUTE_MEMBERS and MOVE_MEMBERS.
        """
        await self._client.delete_guild_scheduled_event(self._server, self.id)

    def fetch_users(
        self,
        *,
        with_member: inputs.Maybe[bool] = msgspec.UNSET,
        most: int | None = None,
    ) -> AsyncGenerator[schedules.GuildScheduledEventUser]:
        """Reads everyone who wants to hear about this planned event.

        Args:
            with_member: Whether to tell who they are in the server too.
            most: How many to read. Without it, all of them.
        """
        return self._client.guild_scheduled_event_users(
            self._server, self.id, with_member=with_member, most=most
        )
