"""The voice calls of a bot, which end when the bot does."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
import contextlib
from typing import TYPE_CHECKING, Final, Self

from phobos import errors
from phobos import intents as intents_lib
from phobos import listeners
from phobos import models
from phobos import plugins as plugins_lib

if TYPE_CHECKING:
    from phobos import voice
    from phobos.bot import accounts

_PATIENCE: Final = 5.0
"""How many seconds the work in a call gets to clean up."""

_VOICE_TYPES: Final = (
    models.ChannelType.GUILD_VOICE,
    models.ChannelType.GUILD_STAGE_VOICE,
)


class Calls:
    """Joins calls while the bot runs, and ends all of them with it."""

    def __init__(
        self,
        *,
        gateway: voice.Gateway,
        intents: intents_lib.Intents,
        dispatcher: listeners.Dispatcher,
        account: accounts.Account,
        plugins: plugins_lib.PluginManager,
    ) -> None:
        """Remembers what `voice.join` needs, and who holds calls."""
        self._gateway = gateway
        self._intents = intents
        self._dispatcher = dispatcher
        self._account = account
        self._plugins = plugins
        self._tasks: list[asyncio.Task[object] | None] = []
        """Who is in a call now. One task can be in several."""

        self._has_ended = False

    @contextlib.asynccontextmanager
    async def join(
        self,
        place: models.Channel | int,
        channel_id: int | None,
        *,
        seconds: float | None,
        self_mute: bool,
        self_deaf: bool,
        follow: bool,
    ) -> AsyncGenerator[voice.VoiceClient]:
        """Does what `Bot.join_call` explains."""
        guild_id, channel_id = _find_place(place, channel_id)
        if intents_lib.Intents.GUILD_VOICE_STATES not in self._intents:
            raise ValueError(
                "join_call needs the intent GUILD_VOICE_STATES. Add it to "
                "`intents`, or Discord cannot tell the bot where the call is."
            )
        user_id = self._account.user.id
        if self._has_ended:
            raise errors.NotConnectedError(
                "The bot is on its way out, so it joins no more calls."
            )
        # At the top of the file, every bot would need the packages of
        # the extra `voice`.
        from phobos import voice  # noqa: PLC0415

        task = asyncio.current_task()
        self._tasks.append(task)
        try:
            async with voice.join(
                self._gateway,
                self._dispatcher,
                user_id=user_id,
                guild_id=guild_id,
                channel_id=channel_id,
                seconds=seconds,
                self_mute=self_mute,
                self_deaf=self_deaf,
                follow=follow,
            ) as call:
                yield call
        finally:
            self._tasks.remove(task)

    async def __aenter__(self) -> Self:
        """Takes calls from now on. A bot can start after `check`."""
        self._has_ended = False
        return self

    async def __aexit__(self, *_: object) -> None:
        """Cancels the work in every call, so that the bot leaves it.

        A song can take an hour, and nobody waits for the rest of it.
        """
        self._has_ended = True
        # The scope of a plugin can hold a call too, and then the bot
        # leaves when the plugin unloads. A cancel in the task of the
        # plugin would close its database first, as after an error.
        tasks = {
            task
            for task in self._tasks
            if task is not None and not self._plugins.owns_task(task)
        }
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=_PATIENCE)


def _find_place(place: object, channel_id: object) -> tuple[int, int]:
    """Returns the IDs of the server and of the channel.

    Raises:
        ValueError: One of them is missing, or this is no voice channel.
    """
    if isinstance(place, int) and isinstance(channel_id, int):
        return place, channel_id
    if not isinstance(place, models.Channel) or channel_id is not None:
        raise ValueError(
            "Write app.join_call(guild_id, channel_id) with two IDs, or "
            "app.join_call(channel). This was a "
            f"{type(place).__name__} and a {type(channel_id).__name__}. "
            "A VoiceState has no channel_id when the person is in no call."
        )
    if place.type not in _VOICE_TYPES:
        raise ValueError(
            f"The channel {place.name} is no voice channel, but a "
            f"{place.type.name}."
        )
    if place.guild_id is None:
        raise ValueError(
            f"The channel {place.name} came without its server. Write "
            "app.join_call(guild_id, channel.id)."
        )
    return place.guild_id, place.id
