"""Files on messages."""

import datetime
import enum

import msgspec

from phobos.models.applications import applications
from phobos.models.basics import unique
from phobos.models.messages import attachment_actions
from phobos.models.users import users

_SPOILER_NAME = "SPOILER_"


class AttachmentFlags(enum.IntFlag):
    """What is special about a file."""

    IS_CLIP = 1 << 0
    """Someone recorded it from a stream."""

    IS_THUMBNAIL = 1 << 1
    """The cover of a post in a media channel. The message hides it."""

    IS_REMIX = 1 << 2
    """Old. Someone changed the picture on a phone."""

    IS_SPOILER = 1 << 3
    """See `Attachment.is_spoiler`, because some have no flag."""

    CONTAINS_EXPLICIT_CONTENT = 1 << 4
    IS_ANIMATED = 1 << 5
    CONTAINS_GORE_CONTENT = 1 << 6
    CONTAINS_SELF_HARM_CONTENT = 1 << 7


_SENSITIVE = (
    AttachmentFlags.CONTAINS_EXPLICIT_CONTENT
    | AttachmentFlags.CONTAINS_GORE_CONTENT
    | AttachmentFlags.CONTAINS_SELF_HARM_CONTENT
)


class Attachment(
    attachment_actions.AttachmentActions,
    unique.Unique,
    frozen=True,
    kw_only=True,
):
    """A file on a message, or one from a command or a form."""

    filename: str = ""
    title: str | None = None
    description: str | None = None
    """A text for people who cannot see it."""

    content_type: str | None = None
    """What kind of file it is, such as `image/png`."""

    size: int = 0
    """In bytes."""

    url: str = ""
    """Works for a limited time. A message that you fetch again has a
    new one.
    """

    proxy_url: str = ""
    """The same file from another address of Discord. It works only for
    pictures, videos and sound.
    """

    width: int | None = None
    """In pixels. Only pictures and videos have it."""

    height: int | None = None
    placeholder: str | None = None
    """A tiny blurred picture to show first: a ThumbHash in base64."""

    placeholder_version: int | None = None
    ephemeral: bool = False
    """Whether Discord deletes it after a while. A file on a message
    stays as long as the message.
    """

    duration_seconds: float | None = msgspec.field(
        default=None, name="duration_secs"
    )
    """Only sound and videos have it."""

    waveform: str | None = None
    """How loud a voice message is over time: up to 256 bytes, as
    base64.
    """

    flags: AttachmentFlags = AttachmentFlags(0)
    clip_participants: tuple[users.User, ...] = ()
    """Who was in the stream, if this is a clip."""

    clip_created_at: datetime.datetime | None = None
    application: applications.Application | None = None
    """The game in the clip, if Discord knows it."""

    @property
    def is_spoiler(self) -> bool:
        """Whether it is hidden until someone clicks on it.

        Some files say it only with their name, which starts with
        `SPOILER_`.
        """
        return bool(
            self.flags & AttachmentFlags.IS_SPOILER
        ) or self.filename.startswith(_SPOILER_NAME)

    @property
    def is_sensitive(self) -> bool:
        """Whether Discord found explicit, bloody or self-harm content.

        Discord may look at it after the message was sent. Then the
        answer comes with a `MessageUpdate`. It has not looked at a file
        from a command or a form, so False says nothing about those.
        """
        return bool(self.flags & _SENSITIVE)
