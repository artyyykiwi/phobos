"""What a bot can do with a file on a message."""

from __future__ import annotations

import asyncio
import os
import pathlib

from phobos.models.basics import connected
from phobos.models.basics import files


class AttachmentActions(connected.Connected):
    """The methods of an attachment."""

    __slots__ = ()

    url: str

    async def read(self, *, most: int = files.MOST) -> bytes:
        """Loads this file into the memory.

        Args:
            most: How many bytes it may have. It is 25 MiB without this.

        Raises:
            errors.NotFoundError: The file is gone, or `url` is too old.
                Fetch the message again for a new one.
            errors.PayloadTooLargeError: It is larger than `most`.
        """
        return await self._client.download(self.url, most=most)

    async def save(
        self, path: str | os.PathLike[str], *, most: int = files.MOST
    ) -> None:
        """Loads this file and writes it to the disk.

            await attachment.save(f"uploads/{attachment.id}.png")

        If something goes wrong, no half of a file is left. An old file
        with this name is replaced only when the new one is complete.

        Args:
            path: The place, with the name of the file. Do not use
                `filename` for it, because a stranger chose that name.
            most: How many bytes it may have. It is 25 MiB without this.

        Raises:
            errors.NotFoundError: The file is gone, or `url` is too old.
                Fetch the message again for a new one.
            errors.PayloadTooLargeError: It is larger than `most`.
            ValueError: `path` is a folder, or its folder does not
                exist.
        """
        place = pathlib.Path(path)
        # A disk can be slow, and the bot has other work to do.
        await asyncio.to_thread(files.check_place, place)
        data = await self.read(most=most)
        await asyncio.to_thread(files.write, place, data)
