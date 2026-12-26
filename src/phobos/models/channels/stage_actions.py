"""What a bot can do with a talk on a stage."""

from __future__ import annotations

from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import snowflakes

if TYPE_CHECKING:
    from phobos.models.channels import stages
    from phobos.models.sending import inputs


class StageInstanceActions(connected.Connected):
    """The methods of a talk."""

    __slots__ = ()

    channel_id: snowflakes.Snowflake | None

    async def edit(
        self,
        *,
        topic: inputs.Maybe[str] = msgspec.UNSET,
        privacy_level: inputs.Maybe[
            stages.StageInstancePrivacyLevel
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> stages.StageInstance:
        """Changes what this talk is about.

        The bot must be a moderator of the stage, as for
        `Channel.create_stage_instance`.

        Args:
            topic: What people talk about, up to 120 characters.
            privacy_level: Who can see it.
            reason: The text for the server's audit log.
        """
        return await self._client.modify_stage_instance(
            self._need(self.channel_id, "channel_id"),
            topic=topic,
            privacy_level=privacy_level,
            reason=reason,
        )

    async def delete(self, *, reason: str | None = None) -> None:
        """Ends this talk. The channel itself stays.

        The bot must be a moderator of the stage, as for
        `Channel.create_stage_instance`.

        Args:
            reason: The text for the server's audit log.
        """
        await self._client.delete_stage_instance(
            self._need(self.channel_id, "channel_id"), reason=reason
        )
