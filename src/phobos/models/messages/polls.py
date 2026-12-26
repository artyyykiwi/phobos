"""Questions that people vote on."""

import datetime

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.expressions import emojis
from phobos.models.users import users as users_lib


class PollLayoutType(enums.OpenEnum):
    """How a poll looks."""

    DEFAULT = 1


class PollMedia(base.Model, frozen=True, kw_only=True):
    """The text of a question or an answer."""

    text: str | None = None
    emoji: emojis.PartialEmoji | None = None
    """Only an answer can have one."""


class PollAnswer(base.Model, frozen=True, kw_only=True):
    """One of the answers that people can pick."""

    answer_id: int
    """Its number in this poll. The first answer has 1 today, but do
    not count on it.
    """

    poll_media: PollMedia = PollMedia()


class PollAnswerCount(base.Model, frozen=True, kw_only=True):
    """How many people picked one answer."""

    id: int
    """The `answer_id` of the answer."""

    count: int = 0
    me_voted: bool = False
    """Whether the bot picked it. Bots cannot vote, so this is False."""


class PollResults(base.Model, frozen=True, kw_only=True):
    """The votes of a poll."""

    is_finalized: bool = False
    """Whether Discord counted for the last time. Before that, the
    numbers may be a little wrong.
    """

    answer_counts: tuple[PollAnswerCount, ...] = ()
    """An answer without votes may be missing. See `count_votes`."""

    def count_votes(self, answer_id: int) -> int:
        """Returns the votes of one answer, or 0 if nobody picked it."""
        return next(
            (
                answer.count
                for answer in self.answer_counts
                if answer.id == answer_id
            ),
            0,
        )


class Poll(base.Model, frozen=True, kw_only=True):
    """A question with answers."""

    question: PollMedia = PollMedia()
    answers: tuple[PollAnswer, ...] = ()
    expiry: datetime.datetime | None = None
    """When it ends. Every poll has an end today, but Discord may change
    that.
    """

    allow_multiselect: bool = False
    """Whether people can pick several answers."""

    layout_type: PollLayoutType | None = None
    results: PollResults | None = None
    """None when Discord did not look. That does not mean that nobody
    voted. A poll that is over always has them.
    """


class PollAnswerVoters(base.Model, frozen=True, kw_only=True):
    """Some of the people who picked one answer."""

    users: tuple[users_lib.User, ...] = ()
