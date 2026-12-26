"""The calls about what an app sells, and who bought it."""

from collections.abc import AsyncGenerator, Sequence

import msgspec

from phobos import models
from phobos.restful import base
from phobos.restful import pages
from phobos.restful import values


class PurchaseMethods(base.Caller):
    """The calls about what an app sells, and who bought it."""

    async def list_skus(self, application_id: int) -> list[models.SKU]:
        """Returns everything that the app sells.

        A subscription comes twice. For the other calls, take the one
        with the type `SUBSCRIPTION`.
        """
        return models.decode(
            await self.request(
                "GET", f"/applications/{application_id:d}/skus"
            ),
            list[models.SKU],
        )

    async def list_entitlements(
        self,
        application_id: int,
        *,
        user_id: values.Maybe[int] = msgspec.UNSET,
        guild_id: values.Maybe[int] = msgspec.UNSET,
        sku_ids: values.Maybe[Sequence[int]] = msgspec.UNSET,
        exclude_ended: values.Maybe[bool] = msgspec.UNSET,
        exclude_deleted: values.Maybe[bool] = msgspec.UNSET,
        before: values.Maybe[int] = msgspec.UNSET,
        after: values.Maybe[int] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> list[models.Entitlement]:
        """Returns some of what people and servers bought.

        `entitlements` reads all of it.

        Args:
            application_id: The ID of the bot's application.
            user_id: Only what this person has.
            guild_id: Only what this server has.
            sku_ids: Only these things.
            exclude_ended: Whether to leave out what is over. It is
                False without this.
            exclude_deleted: Whether to leave out what was taken back.
                It is True without this.
            before: Only purchases with a smaller ID than this one.
            after: Only purchases with a larger ID than this one.
            limit: How many, up to 100, which is also the number without
                this.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/applications/{application_id:d}/entitlements",
                query=values.given(
                    user_id=user_id,
                    guild_id=guild_id,
                    sku_ids=values.commas(sku_ids),
                    exclude_ended=exclude_ended,
                    exclude_deleted=exclude_deleted,
                    before=before,
                    after=after,
                    limit=limit,
                ),
            ),
            list[models.Entitlement],
        )

    def entitlements(
        self,
        application_id: int,
        *,
        user_id: values.Maybe[int] = msgspec.UNSET,
        guild_id: values.Maybe[int] = msgspec.UNSET,
        sku_ids: values.Maybe[Sequence[int]] = msgspec.UNSET,
        exclude_ended: values.Maybe[bool] = msgspec.UNSET,
        exclude_deleted: values.Maybe[bool] = msgspec.UNSET,
        most: int | None = None,
    ) -> AsyncGenerator[models.Entitlement]:
        """Reads everything that people and servers bought.

        Args:
            application_id: The ID of the bot's application.
            user_id: Only what this person has.
            guild_id: Only what this server has.
            sku_ids: Only these things.
            exclude_ended: Whether to leave out what is over. It is
                False without this.
            exclude_deleted: Whether to leave out what was taken back.
                It is True without this.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda after, limit: self.list_entitlements(
                application_id,
                user_id=user_id,
                guild_id=guild_id,
                sku_ids=sku_ids,
                exclude_ended=exclude_ended,
                exclude_deleted=exclude_deleted,
                after=after,
                limit=limit,
            ),
            lambda page: page,
            lambda entitlement: entitlement.id,
            size=100,
            most=most,
            start=0,
        )

    async def get_entitlement(
        self, application_id: int, entitlement_id: int
    ) -> models.Entitlement:
        """Returns one thing that someone bought."""
        return models.decode(
            await self.request(
                "GET",
                f"/applications/{application_id:d}/entitlements"
                f"/{entitlement_id:d}",
            ),
            models.Entitlement,
        )

    async def consume_entitlement(
        self, application_id: int, entitlement_id: int
    ) -> None:
        """Marks something as used up, such as 100 coins.

        After that, the same person can buy it again.
        """
        await self.request(
            "POST",
            f"/applications/{application_id:d}/entitlements"
            f"/{entitlement_id:d}/consume",
        )

    async def create_test_entitlement(
        self,
        application_id: int,
        *,
        sku_id: int,
        owner_id: int,
        owner_type: models.EntitlementOwnerType,
    ) -> models.Entitlement:
        """Gives a subscription to a person or a server for free.

        This is only for tests. It never ends, so delete it with
        `delete_test_entitlement`.

        Args:
            application_id: The ID of the bot's application.
            sku_id: What they get.
            owner_id: The person or the server.
            owner_type: Which of the two it is.
        """
        return models.decode(
            await self.request(
                "POST",
                f"/applications/{application_id:d}/entitlements",
                json=values.given(
                    sku_id=values.snowflake(sku_id),
                    owner_id=values.snowflake(owner_id),
                    owner_type=owner_type,
                ),
            ),
            models.Entitlement,
        )

    async def delete_test_entitlement(
        self, application_id: int, entitlement_id: int
    ) -> None:
        """Takes a subscription for tests away again."""
        await self.request(
            "DELETE",
            f"/applications/{application_id:d}/entitlements"
            f"/{entitlement_id:d}",
        )

    async def list_sku_subscriptions(
        self,
        sku_id: int,
        *,
        user_id: int,
        before: values.Maybe[int] = msgspec.UNSET,
        after: values.Maybe[int] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
    ) -> list[models.Subscription]:
        """Returns the subscriptions of one person.

        `sku_subscriptions` reads all of them.

        Args:
            sku_id: The thing that is for sale.
            user_id: The person. Discord wants to know this from every
                bot.
            before: Only subscriptions with a smaller ID than this one.
            after: Only subscriptions with a larger ID than this one.
            limit: How many, up to 100. It is 50 without this.
        """
        return models.decode(
            await self.request(
                "GET",
                f"/skus/{sku_id:d}/subscriptions",
                query=values.given(
                    user_id=user_id, before=before, after=after, limit=limit
                ),
            ),
            list[models.Subscription],
        )

    def sku_subscriptions(
        self, sku_id: int, *, user_id: int, most: int | None = None
    ) -> AsyncGenerator[models.Subscription]:
        """Reads all subscriptions of one person.

        Args:
            sku_id: The thing that is for sale.
            user_id: The person. Discord wants to know this from every
                bot.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda after, limit: self.list_sku_subscriptions(
                sku_id, user_id=user_id, after=after, limit=limit
            ),
            lambda page: page,
            lambda subscription: subscription.id,
            size=100,
            most=most,
            start=0,
        )

    async def get_sku_subscription(
        self, sku_id: int, subscription_id: int
    ) -> models.Subscription:
        """Returns one subscription."""
        return models.decode(
            await self.request(
                "GET", f"/skus/{sku_id:d}/subscriptions/{subscription_id:d}"
            ),
            models.Subscription,
        )
