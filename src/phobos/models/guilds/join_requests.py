"""People who ask to join a server."""

import datetime

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.users import users


class GuildJoinRequestApplicationStatus(enums.OpenTextEnum):
    """How far a request to join is."""

    STARTED = "STARTED"
    """The person has not sent it yet."""

    SUBMITTED = "SUBMITTED"
    """It waits for a moderator."""

    REJECTED = "REJECTED"
    APPROVED = "APPROVED"


class GuildMemberVerificationFormFieldType(enums.OpenTextEnum):
    """What someone does with a field of the form."""

    TERMS = "TERMS"
    """Accept the rules."""

    TEXT_INPUT = "TEXT_INPUT"
    """Write a line."""

    PARAGRAPH = "PARAGRAPH"
    """Write a longer text."""

    MULTIPLE_CHOICE = "MULTIPLE_CHOICE"
    """Choose one answer."""


class GuildMemberVerificationFormField(base.Model, frozen=True, kw_only=True):
    """A question for people who want to join, and the answer."""

    field_type: GuildMemberVerificationFormFieldType | None = None
    label: str = ""
    description: str = ""
    required: bool = False
    values: tuple[str, ...] = ()
    """The rules, for a field with `TERMS`."""

    placeholder: str = ""
    """What an empty field for text shows."""

    choices: tuple[str, ...] = ()
    """The answers to choose from, for `MULTIPLE_CHOICE`."""

    response: bool | int | str | None = None
    """What the person answered. For `TERMS`, whether they accept. For
    `MULTIPLE_CHOICE`, the place in `choices`, and 0 is the first. None
    without an answer.
    """


class GuildJoinRequest(unique.Identified, frozen=True, kw_only=True):
    """Someone who asks to join a server."""

    guild_id: snowflakes.Snowflake | None = None
    user_id: snowflakes.Snowflake | None = None
    user: users.User | None = None
    created_at: datetime.datetime | None = None
    application_status: GuildJoinRequestApplicationStatus | None = None
    form_responses: tuple[GuildMemberVerificationFormField, ...] | None = None
    reviewed_at: datetime.datetime | None = None
    """When a moderator decided. None before that."""

    actioned_by_user: users.User | None = None
    """The moderator who decided."""

    rejection_reason: str | None = None
    """Only for `REJECTED`."""


class GuildJoinRequestList(base.Model, frozen=True, kw_only=True):
    """Some of the people who ask to join a server."""

    guild_join_requests: tuple[GuildJoinRequest, ...] = ()
    total: int | None = None
    """How many there are, also those that are not in this list."""
