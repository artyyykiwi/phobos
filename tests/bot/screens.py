"""Runs whole bots in a pseudo terminal, as a person sees them."""

import asyncio
from collections.abc import AsyncIterator
import contextlib
import os
import sys

from bot import bot_room
from bot import programs
import fake_discord
from logs import consoles


class Screen:
    """A process, and everything that is on its screen."""

    def __init__(self, process: asyncio.subprocess.Process, end: int) -> None:
        self._process = process
        self._end = end
        self._raw = b""
        self._is_open = True
        asyncio.get_running_loop().add_reader(end, self._read)

    @property
    def text(self) -> str:
        """What is on it, with its escape codes."""
        return self._raw.decode(errors="replace").replace("\r\n", "\n")

    @property
    def plain(self) -> str:
        """What is on it, without the colors."""
        return consoles.CODES.sub("", self.text)

    @property
    def lines(self) -> list[str]:
        """The lines on it, without the colors."""
        return self.plain.splitlines()

    def send_signal(self, number: int) -> None:
        self._process.send_signal(number)

    async def wait_for(self, text: str) -> None:
        await fake_discord.until(lambda: text in self.text, seconds=20)

    async def wait(self) -> int:
        """Waits for the end, and returns the exit code."""
        async with asyncio.timeout(20):
            code = await self._process.wait()
        await fake_discord.until(lambda: not self._is_open)
        return code

    def close(self) -> None:
        asyncio.get_running_loop().remove_reader(self._end)
        os.close(self._end)

    def _read(self) -> None:
        # Linux ends it with an error, and others with nothing.
        piece = b""
        with contextlib.suppress(OSError):
            piece = os.read(self._end, 65536)
        self._raw += piece
        if not piece:
            self._is_open = False
            asyncio.get_running_loop().remove_reader(self._end)


@contextlib.asynccontextmanager
async def showing(
    room: bot_room.Room, *command: object, **variables: str
) -> AsyncIterator[Screen]:
    """Starts a program in a terminal. It never outlives the test."""
    known = {
        "PYTHONPATH": programs.PATHS,
        "DISCORD_TOKEN": bot_room.TOKEN,
        "FAKE_GATEWAY": room.discord.url,
        "FAKE_REST": room.api.url,
    }
    end, inside = os.openpty()
    try:
        process = await asyncio.create_subprocess_exec(
            *(sys.executable, "-u", programs.LAUNCHER, *command),
            env=consoles.environment(**known | variables),
            stdout=inside,
            stderr=inside,
        )
    finally:
        os.close(inside)
    screen = Screen(process, end)
    try:
        yield screen
    finally:
        if process.returncode is None:
            process.kill()
        await process.wait()
        screen.close()
