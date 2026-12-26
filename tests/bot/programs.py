"""Runs whole programs in processes of their own."""

import asyncio
from collections.abc import AsyncIterator
import contextlib
import os
import pathlib
import sys

from bot import bot_room

ROOT = pathlib.Path(__file__).parents[2]
LAUNCHER = pathlib.Path(__file__).with_name("launcher.py")
PATHS = os.pathsep.join(
    str(ROOT / folder) for folder in ("src", "tests", "examples")
)


class Program:
    """A process, and everything that it has written."""

    def __init__(self, process: asyncio.subprocess.Process) -> None:
        self._process = process
        self.written = ""

    def send_signal(self, number: int) -> None:
        self._process.send_signal(number)

    async def read_until(self, text: str) -> None:
        """Waits until the process has written this."""
        async with asyncio.timeout(20):
            while text not in self.written:
                line = await self._process.stdout.readline()
                assert line, f"It has ended:\n{self.written}"
                self.written += line.decode()

    async def wait(self) -> int:
        """Waits for the end, and returns the exit code."""
        async with asyncio.timeout(20):
            rest, _ = await self._process.communicate()
        self.written += rest.decode()
        return self._process.returncode


@contextlib.asynccontextmanager
async def running(
    room: bot_room.Room, *command: object, token: str = bot_room.TOKEN
) -> AsyncIterator[Program]:
    """Starts a file, or `-m` and a module. It never outlives the test."""
    process = await asyncio.create_subprocess_exec(
        *(sys.executable, "-u", LAUNCHER, *command),
        env=os.environ
        | {
            "PYTHONPATH": PATHS,
            "DISCORD_TOKEN": token,
            "FAKE_GATEWAY": room.discord.url,
            "FAKE_REST": room.api.url,
        },
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    try:
        yield Program(process)
    finally:
        if process.returncode is None:
            process.kill()
        await process.communicate()
