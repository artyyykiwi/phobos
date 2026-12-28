"""The place where Discord keeps files, in small, over a real socket."""

import asyncio
from collections.abc import Mapping
from typing import Self

from aiohttp import web


class FakeFiles:
    """The server. Use it with `async with`, and load from `url`."""

    def __init__(self) -> None:
        """Prepares the server. It has no files yet."""
        self.files: dict[str, bytes] = {}
        """What it has, by the path."""

        self.status = 200
        """How it answers. Below 400, `Location` is `leads_to`."""

        self.leads_to = ""
        self.says_size = True
        """Whether the answer says in front how large the file is."""

        self.stops_after: int | None = None
        """After so many bytes, nothing more comes, until `go`."""

        self.breaks = False
        """Whether the connection ends there instead."""

        self.go = asyncio.Event()
        self.stopped = asyncio.Event()
        """Set when it waits for `go`."""

        self.asked: list[str] = []
        """The path of each request, with the query."""

        self.headers: list[Mapping[str, str]] = []
        """All that the client said about itself, for each request."""

        self.sent = 0
        """How many bytes of the files have gone out."""

        self._runner: web.AppRunner | None = None
        self.url = ""

    async def __aenter__(self) -> Self:
        app = web.Application()
        app.router.add_get("/{path:.*}", self._answer)
        self._runner = web.AppRunner(app, shutdown_timeout=0.1)
        await self._runner.setup()
        site = web.TCPSite(self._runner, "127.0.0.1", 0)
        await site.start()
        host, port = self._runner.addresses[0][:2]
        self.url = f"http://{host}:{port}"
        return self

    async def __aexit__(self, *_: object) -> None:
        self.go.set()
        assert self._runner is not None
        await self._runner.cleanup()

    async def _answer(self, request: web.Request) -> web.StreamResponse:
        """Sends a file, or fails as the test wants."""
        self.asked.append(request.raw_path)
        self.headers.append(dict(request.headers))
        if self.status != 200:
            return web.Response(
                status=self.status,
                headers={"Location": self.leads_to} if self.leads_to else {},
            )
        if request.path not in self.files:
            return web.Response(status=404)
        data = self.files[request.path]
        response = web.StreamResponse()
        if self.says_size:
            response.content_length = len(data)
        await response.prepare(request)
        for start in range(0, len(data), 1024):
            if self.stops_after is not None and start >= self.stops_after:
                if self.breaks:
                    assert request.transport is not None
                    request.transport.abort()
                    return response
                self.stopped.set()
                await self.go.wait()
            chunk = data[start : start + 1024]
            await response.write(chunk)
            self.sent += len(chunk)
        return response
