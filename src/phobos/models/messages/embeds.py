"""The classic boxes under a message, as Discord shows them.

To write one, use `phobos.layouts.Embed`.
"""

import datetime
import enum

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.components import components as components_lib
from phobos.models.expressions import emojis


class EmbedType(enums.OpenTextEnum):
    """Where an embed comes from, and how it looks."""

    RICH = "rich"
    """An ordinary one, such as those that bots write."""

    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    GIFV = "gifv"
    """A moving picture that is really a video."""

    ARTICLE = "article"
    LINK = "link"
    POLL_RESULT = "poll_result"
    """How a poll ended. `Embed.poll_result` reads it."""

    COMPONENTS = "components"
    """The preview of a website that built it from components."""


class EmbedFlags(enum.IntFlag):
    """What is special about an embed."""

    CONTAINS_EXPLICIT_CONTENT = 1 << 4
    IS_CONTENT_INVENTORY_ENTRY = 1 << 5
    """It stands for the activity that someone replied to."""

    CONTAINS_GORE_CONTENT = 1 << 6
    CONTAINS_SELF_HARM_CONTENT = 1 << 7


_SENSITIVE = (
    EmbedFlags.CONTAINS_EXPLICIT_CONTENT
    | EmbedFlags.CONTAINS_GORE_CONTENT
    | EmbedFlags.CONTAINS_SELF_HARM_CONTENT
)


class EmbedMediaFlags(enum.IntFlag):
    """What is special about a picture or a video in an embed."""

    IS_ANIMATED = 1 << 5


class EmbedImage(base.Model, frozen=True, kw_only=True):
    """A picture in an embed."""

    url: str | None = None
    """Where the picture is, on any website."""

    proxy_url: str | None = None
    """The same picture from Discord, which hides who looks at it."""

    width: int | None = None
    """In pixels."""

    height: int | None = None
    content_type: str | None = None
    """What kind of file it is, such as `image/png`."""

    placeholder: str | None = None
    """A tiny blurred picture to show first: a ThumbHash in base64."""

    placeholder_version: int | None = None
    description: str | None = None
    """A text for people who cannot see it."""

    flags: EmbedMediaFlags = EmbedMediaFlags(0)


class EmbedVideo(base.Model, frozen=True, kw_only=True):
    """A video in an embed."""

    url: str | None = None
    """Where the video is. This may be a page with a player."""

    proxy_url: str | None = None
    """The same video from Discord."""

    width: int | None = None
    """In pixels."""

    height: int | None = None
    content_type: str | None = None
    """What kind of file it is, such as `video/mp4`."""

    placeholder: str | None = None
    """A tiny blurred picture to show first: a ThumbHash in base64."""

    placeholder_version: int | None = None
    description: str | None = None
    """A text for people who cannot see it."""

    flags: EmbedMediaFlags = EmbedMediaFlags(0)


class EmbedAudio(base.Model, frozen=True, kw_only=True):
    """A sound in an embed."""

    url: str | None = None
    proxy_url: str | None = None
    """The same sound from Discord."""

    content_type: str | None = None
    """What kind of file it is, such as `audio/mpeg`."""

    description: str | None = None


class EmbedProvider(base.Model, frozen=True, kw_only=True):
    """The website behind a preview, such as YouTube."""

    name: str | None = None
    url: str | None = None


class EmbedAuthor(base.Model, frozen=True, kw_only=True):
    """The small line above the title."""

    name: str = ""
    url: str | None = None
    """Where a click on the name leads."""

    icon_url: str | None = None
    proxy_icon_url: str | None = None
    """The same picture from Discord."""


class EmbedFooter(base.Model, frozen=True, kw_only=True):
    """The small line at the bottom."""

    text: str = ""
    icon_url: str | None = None
    proxy_icon_url: str | None = None
    """The same picture from Discord."""


class EmbedField(base.Model, frozen=True, kw_only=True):
    """A title with a text below it."""

    name: str = ""
    value: str = ""
    inline: bool = False
    """Whether other fields may stand beside this one."""


class PollResultEmbed(base.Model, frozen=True, kw_only=True):
    """How a poll ended. `Embed.poll_result` makes one."""

    poll_question_text: str = ""
    total_votes: int = 0
    victor_answer_votes: int = 0
    """The votes of the best answer, or of each one if several won."""

    victor_answer_id: int | None = None
    """The answer that won. None when no single one did."""

    victor_answer_text: str | None = None
    victor_answer_emoji_id: snowflakes.Snowflake | None = None
    victor_answer_emoji_name: str | None = None
    victor_answer_emoji_animated: bool = False

    @property
    def victor_answer_emoji(self) -> emojis.PartialEmoji | None:
        """The emoji of the answer that won, if it has one."""
        if (
            self.victor_answer_emoji_id is None
            and self.victor_answer_emoji_name is None
        ):
            return None
        return emojis.PartialEmoji(
            id=self.victor_answer_emoji_id,
            name=self.victor_answer_emoji_name,
            animated=self.victor_answer_emoji_animated,
        )


class Embed(base.Model, frozen=True, kw_only=True):
    """A box with a title, text and pictures, as Discord shows it."""

    type: EmbedType | None = None
    title: str | None = None
    description: str | None = None
    """The main text."""

    url: str | None = None
    """Where a click on the title leads."""

    timestamp: datetime.datetime | None = None
    """The time beside the footer. Whoever wrote the embed chose it."""

    color: int | None = None
    """The line on the left, such as `0x5865F2`."""

    footer: EmbedFooter | None = None
    image: EmbedImage | None = None
    """The large picture."""

    thumbnail: EmbedImage | None = None
    """The small picture in the corner."""

    video: EmbedVideo | None = None
    audio: EmbedAudio | None = None
    provider: EmbedProvider | None = None
    author: EmbedAuthor | None = None
    fields: tuple[EmbedField, ...] = ()
    components: tuple[components_lib.Component, ...] = ()
    """Only filled for the type `COMPONENTS`."""

    flags: EmbedFlags | None = None
    """None is the same as no flags."""

    @property
    def is_sensitive(self) -> bool:
        """Whether Discord found explicit, bloody or self-harm content.

        Discord may look at it after the message was sent. Then the
        answer comes with a `MessageUpdate`.
        """
        return bool((self.flags or EmbedFlags(0)) & _SENSITIVE)

    @property
    def poll_result(self) -> PollResultEmbed | None:
        """How a poll ended, if this embed says so.

        Discord hides the numbers in `fields`, as text.

        Raises:
            errors.DecodeError: Discord wrote something that is not a
                number where one belongs.
        """
        if self.type != EmbedType.POLL_RESULT:
            return None
        values = {field.name: field.value for field in self.fields}
        return base.decode(base.encode(values), PollResultEmbed)
