"""Threads that Discord sends together with their messages."""

from phobos.models.basics import base
from phobos.models.channels import channels
from phobos.models.channels import threads as threads_lib
from phobos.models.messages import messages


class CreatedThread(channels.Channel, frozen=True, kw_only=True):
    """A thread that the bot just started."""

    message: messages.Message | None = None
    """The first message. Only a post in a forum has it here."""


class ThreadList(base.Model, frozen=True, kw_only=True):
    """Some of the threads in a channel or a server."""

    threads: tuple[channels.Channel, ...] = ()
    members: tuple[threads_lib.ThreadMember, ...] = ()
    """The bot itself, once for each of the threads that it is in. The
    `id` says which thread it is.
    """

    has_more: bool = False
    """Whether there may be more of them. Ask again for the rest."""

    first_messages: tuple[messages.Message, ...] = ()


class ThreadSearch(ThreadList, frozen=True, kw_only=True):
    """The threads that a search found."""

    total_results: int = 0
    """How many threads fit, also those that are not in this list."""
