"""The calls about webhooks."""

import msgspec

from phobos import models
from phobos.restful import base
from phobos.restful import values


class WebhookMethods(base.Caller):
    """The calls about webhooks."""

    async def create_webhook(
        self,
        channel_id: int,
        *,
        name: str,
        avatar: values.Maybe[bytes | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Webhook:
        """Makes a webhook, which can post without the bot.

        Treat its `token` and `url` like a password. `WebhookClient`
        posts with the URL.

        The bot needs the permission MANAGE_WEBHOOKS.

        Args:
            channel_id: The channel.
            name: Up to 80 characters. The words `clyde` and `discord`
                are not allowed.
            avatar: The bytes of its picture.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "POST",
                f"/channels/{channel_id:d}/webhooks",
                json=values.given(name=name, avatar=values.picture(avatar)),
                reason=reason,
            ),
            models.Webhook,
        )

    async def get_channel_webhooks(
        self, channel_id: int
    ) -> list[models.Webhook]:
        """Returns the webhooks of a channel.

        The bot needs the permission MANAGE_WEBHOOKS.
        """
        return models.decode(
            await self.request("GET", f"/channels/{channel_id:d}/webhooks"),
            list[models.Webhook],
        )

    async def get_guild_webhooks(self, guild_id: int) -> list[models.Webhook]:
        """Returns the webhooks of a server.

        The bot needs the permission MANAGE_WEBHOOKS.
        """
        return models.decode(
            await self.request("GET", f"/guilds/{guild_id:d}/webhooks"),
            list[models.Webhook],
        )

    async def get_webhook(self, webhook_id: int) -> models.Webhook:
        """Returns a webhook.

        The bot needs the permission MANAGE_WEBHOOKS, unless it made the
        webhook.
        """
        return models.decode(
            await self.request("GET", f"/webhooks/{webhook_id:d}"),
            models.Webhook,
        )

    async def modify_webhook(
        self,
        webhook_id: int,
        *,
        name: values.Maybe[str] = msgspec.UNSET,
        avatar: values.Maybe[bytes | None] = msgspec.UNSET,
        channel_id: values.Maybe[int] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Webhook:
        """Changes a webhook. Its URL stays the same.

        The bot needs the permission MANAGE_WEBHOOKS.

        Args:
            webhook_id: The webhook.
            name: Up to 80 characters. The words `clyde` and `discord`
                are not allowed.
            avatar: The bytes of its picture. None removes it.
            channel_id: The channel to move it to.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "PATCH",
                f"/webhooks/{webhook_id:d}",
                json=values.given(
                    name=name,
                    avatar=values.picture(avatar),
                    channel_id=values.snowflake(channel_id),
                ),
                reason=reason,
            ),
            models.Webhook,
        )

    async def delete_webhook(
        self, webhook_id: int, *, reason: str | None = None
    ) -> None:
        """Deletes a webhook for good.

        Its URL stops working at once, for everyone who has it.

        The bot needs the permission MANAGE_WEBHOOKS.
        """
        await self.request(
            "DELETE", f"/webhooks/{webhook_id:d}", reason=reason
        )
