"""Activities that run at this moment: games and apps inside Discord."""

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.messages import attachments


class ActivityLocationKind(enums.OpenTextEnum):
    """What kind of place an activity runs in."""

    GUILD_CHANNEL = "gc"
    PRIVATE_CHANNEL = "pc"
    """A DM or a group."""

    PARTY = "party"


class ActivityLocation(base.Model, frozen=True, kw_only=True):
    """Where an activity runs."""

    id: str
    """Text that names the place. This is not the ID of a channel."""

    kind: ActivityLocationKind | None = None
    channel_id: snowflakes.Snowflake | None = None
    guild_id: snowflakes.Snowflake | None = None
    """None outside a server."""


class ActivityInstance(base.Model, frozen=True, kw_only=True):
    """One round of an activity. Everyone in it sees the same."""

    instance_id: str
    """The same text that the activity gets from Discord's SDK."""

    application_id: snowflakes.Snowflake | None = None
    launch_id: snowflakes.Snowflake | None = None
    location: ActivityLocation | None = None
    users: tuple[snowflakes.Snowflake, ...] = ()
    """The IDs of the people who are in it now."""


class ActivityAttachment(base.Model, frozen=True, kw_only=True):
    """What Discord answers when an activity uploads a file."""

    attachment: attachments.Attachment | None = None
    """People can share its `url`. The file does not stay forever."""
