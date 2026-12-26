"""Messages, and the files on them."""

import datetime

from phobos.models import base
from phobos.models import components as components_lib
from phobos.models import snowflakes
from phobos.models import users


class Attachment(base.Model, frozen=True, kw_only=True):
    """A file on a message."""

    id: snowflakes.Snowflake
    filename: str = ""
    description: str | None = None
    content_type: str | None = None
    size: int = 0
    url: str = ""
    width: int | None = None
    height: int | None = None


class Message(base.Model, frozen=True, kw_only=True):
    """A message in a channel."""

    id: snowflakes.Snowflake
    channel_id: snowflakes.Snowflake
    author: users.User
    content: str = ""
    """Mostly empty without the Message Content intent."""

    timestamp: datetime.datetime | None = None
    edited_timestamp: datetime.datetime | None = None
    mentions: tuple[users.User, ...] = ()
    attachments: tuple[Attachment, ...] = ()
    components: tuple[components_lib.Component, ...] = ()
    webhook_id: snowflakes.Snowflake | None = None
