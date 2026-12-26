"""Rules that Discord enforces for a server, without any moderator."""

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.moderation import rule_actions


class AutoModerationEventType(enums.OpenEnum):
    """When Discord checks a rule."""

    MESSAGE_SEND = 1
    """Someone writes a message, or edits one."""

    MEMBER_UPDATE = 2
    """Someone changes their profile."""


class AutoModerationTriggerType(enums.OpenEnum):
    """What a rule looks for.

    A server can have six rules with `KEYWORD`, and one of every other
    kind.
    """

    KEYWORD = 1
    """Words that the server chose, in messages."""

    SPAM = 3
    KEYWORD_PRESET = 4
    """Words from lists that Discord keeps."""

    MENTION_SPAM = 5
    """Too many mentions in one message."""

    MEMBER_PROFILE = 6
    """Words that the server chose, in profiles."""


class AutoModerationKeywordPresetType(enums.OpenEnum):
    """A list of bad words that Discord keeps."""

    PROFANITY = 1
    """Swear words."""

    SEXUAL_CONTENT = 2
    SLURS = 3
    """Insults and hate speech."""


class AutoModerationTriggerMetadata(base.Model, frozen=True, kw_only=True):
    """The details of what a rule looks for.

    Each kind of rule uses only some of the fields.
    """

    keyword_filter: tuple[str, ...] = ()
    """Forbidden words and phrases. Capital letters do not matter.

    `car` finds only this word, `car*` finds `cart` too, `*car` finds
    `oscar`, and `*car*` finds `scary`. Only for `KEYWORD` and
    `MEMBER_PROFILE`. Up to 1,000 of them, with 60 characters each.
    """

    regex_patterns: tuple[str, ...] = ()
    """Forbidden patterns, in the dialect of Rust and not of Python.

    Only for `KEYWORD` and `MEMBER_PROFILE`. Up to 10 of them, with 260
    characters each.
    """

    presets: tuple[AutoModerationKeywordPresetType, ...] = ()
    """The lists of Discord to use. Only for `KEYWORD_PRESET`."""

    allow_list: tuple[str, ...] = ()
    """Words and phrases that are fine, written like `keyword_filter`.

    Each has up to 60 characters. A rule with `KEYWORD_PRESET` can have
    1,000 of them. One with `KEYWORD` or `MEMBER_PROFILE` can have 100.
    """

    mention_total_limit: int | None = None
    """How many people and roles one message may mention, up to 50.

    Only for `MENTION_SPAM`.
    """

    mention_raid_protection_enabled: bool = False
    """Whether Discord also looks for many people who mention at once.

    Only for `MENTION_SPAM`.
    """


class AutoModerationActionType(enums.OpenEnum):
    """What Discord does when a rule finds something."""

    BLOCK_MESSAGE = 1
    """Nobody gets to see the message."""

    SEND_ALERT_MESSAGE = 2
    """A copy goes to a channel, where moderators can look at it."""

    TIMEOUT = 3
    """The person cannot write or speak for a while.

    Only for `KEYWORD` and `MENTION_SPAM`. Whoever sets it up needs the
    permission `MODERATE_MEMBERS`.
    """

    BLOCK_MEMBER_INTERACTION = 4
    """The person can do almost nothing in the server.

    The audit log calls this a quarantine.
    """


class AutoModerationActionMetadata(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """The details of an action. Each kind of action uses one field."""

    channel_id: snowflakes.Snowflake | None = None
    """Where the copy goes. Only for `SEND_ALERT_MESSAGE`."""

    duration_seconds: int | None = None
    """Only for `TIMEOUT`. Up to 2,419,200, which is four weeks."""

    custom_message: str | None = None
    """Why the message is blocked. Only its author can read this.

    Only for `BLOCK_MESSAGE`. Up to 150 characters.
    """


class AutoModerationAction(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """One thing that Discord does when a rule finds something."""

    type: AutoModerationActionType | None = None
    metadata: AutoModerationActionMetadata = AutoModerationActionMetadata()


class AutoModerationRule(
    rule_actions.AutoModerationRuleActions,
    unique.Unique,
    frozen=True,
    kw_only=True,
):
    """What is forbidden in a server, and what happens then.

    A bot needs the permission `MANAGE_GUILD` to see or change rules.
    """

    guild_id: snowflakes.Snowflake | None = None
    name: str = ""
    creator_id: snowflakes.Snowflake | None = None
    """Who made the rule. Others may have changed it since then."""

    event_type: AutoModerationEventType | None = None
    trigger_type: AutoModerationTriggerType | None = None
    trigger_metadata: AutoModerationTriggerMetadata = (
        AutoModerationTriggerMetadata()
    )
    actions: tuple[AutoModerationAction, ...] = ()
    enabled: bool = False
    exempt_roles: tuple[snowflakes.Snowflake, ...] = ()
    """Whoever has one of these roles is free of the rule. Up to 20."""

    exempt_channels: tuple[snowflakes.Snowflake, ...] = ()
    """Where the rule does not count. Up to 50."""
