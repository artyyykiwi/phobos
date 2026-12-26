"""What a bot can do with a webhook."""

from __future__ import annotations

from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import snowflakes

if TYPE_CHECKING:
    from phobos.models.channels import webhooks
    from phobos.models.sending import inputs


class WebhookActions(connected.Connected):
    """The methods of a webhook."""

    __slots__ = ()

    id: snowflakes.Snowflake

    async def edit(
        self,
        *,
        name: inputs.Maybe[str] = msgspec.UNSET,
        avatar: inputs.Maybe[bytes | None] = msgspec.UNSET,
        channel_id: inputs.Maybe[int] = msgspec.UNSET,
        reason: str | None = None,
    ) -> webhooks.Webhook:
        """Changes this webhook. Its URL stays the same.

        The bot needs the permission MANAGE_WEBHOOKS.

        Args:
            name: Up to 80 characters. The words `clyde` and `discord`
                are not allowed.
            avatar: The bytes of its picture. None removes it.
            channel_id: The channel to move it to.
            reason: The text for the server's audit log.
        """
        return await self._client.modify_webhook(
            self.id,
            name=name,
            avatar=avatar,
            channel_id=channel_id,
            reason=reason,
        )

    async def delete(self, *, reason: str | None = None) -> None:
        """Deletes this webhook for good.

        Its URL stops working at once, for everyone who has it.

        The bot needs the permission MANAGE_WEBHOOKS.

        Args:
            reason: The text for the server's audit log.
        """
        await self._client.delete_webhook(self.id, reason=reason)
