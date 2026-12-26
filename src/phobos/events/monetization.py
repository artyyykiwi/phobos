"""What people buy in the app. With shards, only shard 0 hears it."""

from phobos import models
from phobos.events import base


class EntitlementEvent(base.Event):
    """Something happened to one entitlement: what someone may use."""

    __slots__ = ()

    id: models.Snowflake
    sku_id: models.Snowflake | None
    user_id: models.Snowflake | None
    guild_id: models.Snowflake | None


class EntitlementCreate(
    models.Entitlement, EntitlementEvent, frozen=True, kw_only=True
):
    """A person or a server got something that the app sells."""


class EntitlementUpdate(
    models.Entitlement, EntitlementEvent, frozen=True, kw_only=True
):
    """An entitlement changed.

    If it belongs to a subscription, the subscription is over now, and
    `ends_at` says since when. Nothing comes when it is renewed.
    """


class EntitlementDelete(
    models.Entitlement, EntitlementEvent, frozen=True, kw_only=True
):
    """An entitlement was taken away, for example after a refund.

    This is rare. One that is simply over sends no such event.
    """


class SubscriptionEvent(base.Event):
    """Something happened to one subscription.

    Do not use these events to decide what someone may use. An
    `EntitlementEvent` tells that.
    """

    __slots__ = ()

    id: models.Snowflake
    user_id: models.Snowflake | None
    status: models.SubscriptionStatus | None


class SubscriptionCreate(
    models.Subscription, SubscriptionEvent, frozen=True, kw_only=True
):
    """Someone starts a subscription.

    `status` can still be `INACTIVE`. Then a `SubscriptionUpdate` says
    when it is active.
    """


class SubscriptionUpdate(
    models.Subscription, SubscriptionEvent, frozen=True, kw_only=True
):
    """A subscription was renewed, cancelled or changed, or it ended."""


class SubscriptionDelete(
    models.Subscription, SubscriptionEvent, frozen=True, kw_only=True
):
    """A subscription is gone. This is rare.

    One that ends is not deleted. It gets another `status`.
    """
