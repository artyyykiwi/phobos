"""What apps sell, and who bought it."""

import datetime
import enum

from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.basics import unique


class SKUType(enums.OpenEnum):
    """How people pay for something, and how long they have it."""

    DURABLE = 2
    """They pay once and keep it."""

    CONSUMABLE = 3
    """They pay once, use it up, and can buy it again."""

    SUBSCRIPTION = 5
    """They pay again and again."""

    SUBSCRIPTION_GROUP = 6
    """Discord makes one beside each subscription. Nobody can buy it."""


class SKUFlags(enum.IntFlag):
    """Whether people can buy something, and for whom."""

    AVAILABLE = 1 << 2
    """People can buy it now."""

    GUILD_SUBSCRIPTION = 1 << 7
    """One person pays, and everyone in one server has it."""

    USER_SUBSCRIPTION = 1 << 8
    """One person pays, and has it in every server."""


class SKU(unique.Unique, frozen=True, kw_only=True):
    """Something that an app sells.

    A subscription appears twice: once as itself, and once as its
    group. Use the one with the type `SUBSCRIPTION`.
    """

    type: SKUType | None = None
    application_id: snowflakes.Snowflake | None = None
    name: str = ""
    slug: str = ""
    """The name as a part of a web address."""

    flags: SKUFlags = SKUFlags(0)


class EntitlementType(enums.OpenEnum):
    """Why someone has something."""

    PURCHASE = 1
    PREMIUM_SUBSCRIPTION = 2
    """They have Nitro."""

    DEVELOPER_GIFT = 3
    TEST_MODE_PURCHASE = 4
    """A developer tried the shop. Nobody paid."""

    FREE_PURCHASE = 5
    """It cost nothing at that time."""

    USER_GIFT = 6
    PREMIUM_PURCHASE = 7
    """It was free for them because of Nitro."""

    APPLICATION_SUBSCRIPTION = 8
    QUEST_REWARD = 10


class EntitlementOwnerType(enums.OpenEnum):
    """Who gets a test entitlement."""

    GUILD = 1
    USER = 2


class EntitlementFulfillmentStatus(enums.OpenEnum):
    """Whether a game gave someone the thing that they bought.

    Discord does not explain the single values.
    """

    UNKNOWN = 0
    FULFILLMENT_NOT_NEEDED = 1
    FULFILLMENT_NEEDED = 2
    FULFILLED = 3
    FULFILLMENT_FAILED = 4
    UNFULFILLMENT_NEEDED = 5
    UNFULFILLED = 6
    UNFULFILLMENT_FAILED = 7


class Entitlement(unique.Unique, frozen=True, kw_only=True):
    """The right to use something that an app sells."""

    type: EntitlementType | None = None
    sku_id: snowflakes.Snowflake | None = None
    application_id: snowflakes.Snowflake | None = None
    user_id: snowflakes.Snowflake | None = None
    """Who has it. It can be there together with `guild_id`."""

    guild_id: snowflakes.Snowflake | None = None
    """The server, if everyone in it has it."""

    subscription_id: snowflakes.Snowflake | None = None
    """None if nobody pays for it again and again."""

    starts_at: datetime.datetime | None = None
    """None if it is valid from the beginning."""

    ends_at: datetime.datetime | None = None
    """None if no end is known.

    A subscription gets this date only when it is over.
    """

    deleted: bool = False
    """Whether it was taken away, for example after a refund."""

    consumed: bool = False
    """Whether it is used up. Only a `SKUType.CONSUMABLE` can be."""

    gifter_user_id: snowflakes.Snowflake | None = None
    parent_id: snowflakes.Snowflake | None = None
    """Discord does not say what it points to."""

    fulfilled_at: datetime.datetime | None = None
    """When a game gave it to the player."""

    fulfillment_status: EntitlementFulfillmentStatus | None = None

    @property
    def is_active(self) -> bool:
        """Whether it gives something at this moment.

        It does not when it is deleted, used up, over, or not yet valid.
        """
        now = datetime.datetime.now(datetime.UTC)
        return (
            not self.deleted
            and not self.consumed
            and (self.starts_at is None or self.starts_at <= now)
            and (self.ends_at is None or now < self.ends_at)
        )

    async def consume(self) -> None:
        """Marks this as used up, such as 100 coins.

        After that, the same person can buy it again.
        """
        application_id = self._need(self.application_id, "application_id")
        await self._client.consume_entitlement(application_id, self.id)


class SubscriptionStatus(enums.OpenEnum):
    """Whether someone still pays.

    It does not say whether they have what they paid for. Look at their
    `Entitlement` for that.
    """

    ACTIVE = 0
    INACTIVE = 1
    """Discord takes no money now."""

    ENDING = 2
    """They cancelled, but the period that they paid is not over."""


class Subscription(unique.Unique, frozen=True, kw_only=True):
    """Something that someone pays for again and again."""

    id: snowflakes.Snowflake
    """Its `created_at` is when the subscription began."""

    user_id: snowflakes.Snowflake | None = None
    sku_ids: tuple[snowflakes.Snowflake, ...] = ()
    entitlement_ids: tuple[snowflakes.Snowflake, ...] = ()
    renewal_sku_ids: tuple[snowflakes.Snowflake, ...] | None = None
    """What they will pay for from the next period on."""

    current_period_start: datetime.datetime | None = None
    current_period_end: datetime.datetime | None = None
    status: SubscriptionStatus | None = None
    canceled_at: datetime.datetime | None = None
    country: str | None = None
    """Where they pay, as two letters. Bots do not get it."""
