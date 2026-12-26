"""What a bot can search for in a server, and what it gets."""

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.channels import channels
from phobos.models.channels import threads as threads_lib
from phobos.models.messages import messages as messages_lib


class SearchAuthorType(enums.OpenTextEnum):
    """Who wrote the messages to search for.

    A minus in front leaves them out: `f"-{SearchAuthorType.BOT}"`.
    """

    USER = "user"
    BOT = "bot"
    WEBHOOK = "webhook"


class SearchHasType(enums.OpenTextEnum):
    """What the messages to search for contain.

    A minus in front leaves them out: `f"-{SearchHasType.LINK}"`.
    """

    IMAGE = "image"
    SOUND = "sound"
    VIDEO = "video"
    FILE = "file"
    """A file of any kind."""

    STICKER = "sticker"
    EMBED = "embed"
    LINK = "link"
    POLL = "poll"
    SNAPSHOT = "snapshot"
    """A forwarded message."""


class SearchEmbedType(enums.OpenTextEnum):
    """What the embeds to search for show.

    These are wider groups than `EmbedType`.
    """

    IMAGE = "image"
    VIDEO = "video"
    GIF = "gif"
    """Search may miss messages from before 24 February 2026."""

    SOUND = "sound"
    ARTICLE = "article"


class SearchSortMode(enums.OpenTextEnum):
    """Which messages come first."""

    TIMESTAMP = "timestamp"
    """By their age. This is what Discord does if nobody asks."""

    RELEVANCE = "relevance"
    """The best matches. The order cannot be turned around then."""


class SearchMessage(messages_lib.Message, frozen=True, kw_only=True):
    """A message that a search found. It never has `reactions`.

    Discord does not explain the fields that only this class has. Their
    names say what they seem to be.
    """

    hit: bool = True
    """Whether it matches. Discord used to send the messages around it
    too.
    """

    restriction_count: int | None = None
    author_restriction_count: int | None = None
    source_author_restriction_count: int | None = None
    forward_source_author_id: snowflakes.Snowflake | None = None


class MessageSearchResults(base.Model, frozen=True, kw_only=True):
    """The answer to a search in a server.

    A bot needs the permission `READ_MESSAGE_HISTORY` and the Message
    Content intent.
    """

    messages: tuple[tuple[SearchMessage, ...], ...] = ()
    """Lists in a list, for historical reasons. `hits` is easier."""

    total_results: int = 0
    """How many messages match in all. It may be a little wrong while
    people write and delete.
    """

    doing_deep_historical_index: bool = False
    """Whether Discord still reads old messages of this server. Until it
    is done, some are missing.
    """

    documents_indexed: int | None = None
    """How many messages it has read so far, if it reads now."""

    threads: tuple[channels.Channel, ...] | None = None
    """The threads that the messages are in, if there are any."""

    members: tuple[threads_lib.ThreadMember, ...] | None = None
    """The bot in each of these threads that it joined."""

    @property
    def hits(self) -> tuple[SearchMessage, ...]:
        """Every message that matches, in the order of Discord.

        One page may have fewer than you asked for, also when there are
        more. Count with the offset, and not with this. The offset ends
        at 9975. After that, ask for messages before the oldest ID.
        """
        return tuple(
            message
            for group in self.messages
            for message in group
            if message.hit
        )


class SearchIndexNotReady(base.Model, frozen=True, kw_only=True):
    """Says that Discord must read the messages of the server first."""

    message: str = ""
    """A sentence from Discord for developers."""

    code: int = 0
    documents_indexed: int = 0
    """How many messages it has read so far."""

    retry_after: int = 0
    """Seconds until the next try. Wait a short time also for 0."""
