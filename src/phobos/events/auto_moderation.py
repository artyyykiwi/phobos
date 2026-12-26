"""AutoMod: its rules, and what they caught."""

from phobos import models
from phobos.events import base


class AutoModerationRuleEvent(base.Event):
    """Something happened to one rule of AutoMod.

    These events need the intent `AUTO_MODERATION_CONFIGURATION`, and
    the bot needs the permission `MANAGE_GUILD`.
    """

    __slots__ = ()

    id: models.Snowflake
    guild_id: models.Snowflake | None
    name: str


class AutoModerationRuleCreate(
    models.AutoModerationRule,
    AutoModerationRuleEvent,
    frozen=True,
    kw_only=True,
):
    """A rule is new."""


class AutoModerationRuleUpdate(
    models.AutoModerationRule,
    AutoModerationRuleEvent,
    frozen=True,
    kw_only=True,
):
    """A rule changed. Being turned on or off is such a change."""


class AutoModerationRuleDelete(
    models.AutoModerationRule,
    AutoModerationRuleEvent,
    frozen=True,
    kw_only=True,
):
    """A rule is gone. This is how it looked."""


class AutoModerationActionExecution(
    models.Model, base.Event, frozen=True, kw_only=True
):
    """AutoMod did something, such as blocking a message.

    A rule can do several things. Each of them has an event of its own.
    It needs the intent `AUTO_MODERATION_EXECUTION`, and the bot needs
    the permission `MANAGE_GUILD`.
    """

    guild_id: models.Snowflake
    rule_id: models.Snowflake
    rule_trigger_type: models.AutoModerationTriggerType | None = None
    action: models.AutoModerationAction = models.AutoModerationAction()
    """What it did."""

    user_id: models.Snowflake
    """Who wrote it."""

    channel_id: models.Snowflake | None = None
    message_id: models.Snowflake | None = None
    """None if the message was blocked, or if it was no message."""

    alert_system_message_id: models.Snowflake | None = None
    """The message to the moderators. Only a `SEND_ALERT_MESSAGE` has
    one.
    """

    content: str = ""
    """The whole text. Without the intent `MESSAGE_CONTENT`, it is
    empty.
    """

    matched_keyword: str | None = None
    """The word or pattern of the rule."""

    matched_content: str | None = None
    """The part of the text that fits it. This needs the intent
    `MESSAGE_CONTENT` too.
    """
