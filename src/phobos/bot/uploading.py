"""Tells Discord which commands the bot has."""

import asyncio
from collections.abc import Sequence
import contextlib
import logging
from typing import Self

from phobos import commands as commands_lib
from phobos import errors
from phobos import events
from phobos import listeners
from phobos import models
from phobos import restful

_log = logging.getLogger(__name__)


class CommandUploader(listeners.NamedListener):
    """Uploads the commands when they have changed.

    Discord keeps the commands of a bot, also while it is offline. An
    upload replaces all of them. So a bot that never had a command
    uploads nothing, because another program may have done that.

    Example:
        async with uploader:
            ...  # Uploads after `Ready`, and after `look` later.
    """

    def __init__(
        self, commands: commands_lib.CommandRegistry, rest: restful.RESTClient
    ) -> None:
        """Remembers where the commands come from and where they go."""
        self._commands = commands
        self._rest = rest
        self._application_id: models.Snowflake | None = None
        self._wanted: Sequence[models.ApplicationCommand] = ()
        self._uploaded = _summarize(())
        self._has_news = asyncio.Event()
        self._one_at_a_time = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> Self:
        """Starts to upload in the background."""
        self.look()
        self._task = asyncio.create_task(self._keep_uploading())
        return self

    async def __aexit__(self, *_: object) -> None:
        """Stops. After this, nothing goes to Discord by itself."""
        if self._task is not None:
            self._task.cancel()
            await asyncio.wait([self._task])

    async def on_ready(self, event: events.Ready) -> None:
        """Learns whose commands they are."""
        if event.application is not None:
            self._application_id = event.application.id
            self._has_news.set()

    def look(self) -> None:
        """Takes the commands as they are now, and never waits.

        Call this when a change is complete. In the middle of a reload,
        the old commands are gone and the new ones are not there yet.
        """
        # `StartCheck` finds the same mistake, and says it loudly.
        with contextlib.suppress(errors.CommandError):
            self._wanted = self._commands.payload()
            self._has_news.set()

    async def upload(self) -> None:
        """Uploads the commands, also if they have not changed.

        Raises:
            errors.CommandError: Discord would refuse them.
            errors.HTTPError: Discord refused them.
            errors.NotConnectedError: Discord has not said yet which
                application this is.
            errors.UnreachableError: The connection failed.
        """
        if self._application_id is None:
            raise errors.NotConnectedError(
                "The bot can upload its commands only after Discord has sent "
                "the event Ready."
            )
        self._wanted = self._commands.payload()
        await self._send(self._application_id, only_news=False)

    async def _keep_uploading(self) -> None:
        """Uploads after each change, until somebody cancels it."""
        while True:
            await self._has_news.wait()
            self._has_news.clear()
            if self._application_id is None:
                continue  # `Ready` brings it, and starts this again.
            try:
                await self._send(self._application_id, only_news=True)
            except Exception:  # The next change may work again.
                _log.exception(
                    "The commands were not uploaded. The bot goes on, but "
                    "people see the old ones. Try again with "
                    "app.upload_commands()"
                )

    async def _send(self, application_id: int, *, only_news: bool) -> None:
        """Replaces what Discord knows, or only if it differs."""
        async with self._one_at_a_time:
            wanted = self._wanted
            summary = _summarize(wanted)
            if only_news and summary == self._uploaded:
                return
            await self._rest.set_commands(application_id, wanted)
            self._uploaded = summary
        _log.info(
            "Uploaded %d %s",
            len(wanted),
            "command" if len(wanted) == 1 else "commands",
        )


def _summarize(
    commands: Sequence[models.ApplicationCommand],
) -> frozenset[bytes]:
    """Returns what to compare. The order does not matter to Discord."""
    return frozenset(models.encode(command) for command in commands)
