"""Discord's REST API in small, over a real socket.

It reads uploads the way a real server does, follows Discord's rules for
pings, keeps its own rate limits, and can fail in every way a test needs.
"""

import asyncio
import bisect
import collections
from collections.abc import Mapping, Sequence
import dataclasses
import itertools
import re
from typing import Any, Self
import urllib.parse

from aiohttp import web
import msgspec

from fake_discord import components as components_lib
from fake_discord import interactions as interactions_lib
from fake_discord import oauth as oauth_lib
from fake_discord import shapes
from fake_discord import waiting
from fake_discord import webhooks as webhooks_lib

TOKEN = "fake-token"
WEBHOOK_TOKEN = "webhook-token"
STICKERS = {"image/png", "image/gif", "application/json"}
"""What a file must say about itself to become a sticker."""

LAYOUT_FLAG = 1 << 15
SILENT_FLAG = 1 << 12

type Json = dict[str, Any]


@dataclasses.dataclass
class Upload:
    """A part of a form that arrived as a file."""

    filename: str
    data: bytes
    content_type: str = ""
    """What the client says that it is."""


@dataclasses.dataclass
class Call:
    """One request, as the server read it."""

    method: str
    path: str
    query: dict[str, str]
    headers: Mapping[str, str]
    json: Any
    files: dict[str, Upload]
    fields: dict[str, str]
    raw_path: str
    at: float
    is_form: bool
    pairs: list[tuple[str, str]]
    """The whole query. A name with several values is there more often."""


@dataclasses.dataclass
class RouteLimit:
    """A limit that starts again after some seconds."""

    name: str
    size: int
    seconds: float
    used: dict[str, int] = dataclasses.field(default_factory=dict)
    ends: dict[str, float] = dataclasses.field(default_factory=dict)

    def count(self, owner: str, now: float) -> tuple[bool, dict[str, str]]:
        """Counts one call. Returns if it fits, and the headers."""
        if now >= self.ends.get(owner, 0):
            self.used[owner] = 0
            self.ends[owner] = now + self.seconds
        fits = self.used[owner] < self.size
        self.used[owner] += fits
        return fits, {
            "X-RateLimit-Bucket": self.name,
            "X-RateLimit-Limit": str(self.size),
            "X-RateLimit-Remaining": str(self.size - self.used[owner]),
            "X-RateLimit-Reset": f"{self.ends[owner]:.3f}",
            "X-RateLimit-Reset-After": f"{self.ends[owner] - now:.3f}",
        }


class RefusedError(Exception):
    """Discord's answer when it does not like a call."""

    def __init__(
        self,
        status: int,
        code: int,
        message: str,
        *,
        headers: Mapping[str, str] | None = None,
        **more: object,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.body = {"code": code, "message": message} | more
        self.headers = dict(headers or {})


def too_fast(seconds: float, scope: str, *, body: bool = True) -> RefusedError:
    everyone = scope == "global"
    headers = {"Retry-After": f"{seconds:.3f}", "X-RateLimit-Scope": scope}
    if everyone:
        headers["X-RateLimit-Global"] = "true"
    refused = RefusedError(
        429,
        0,
        "You are being rate limited.",
        headers=headers,
        retry_after=round(seconds, 3),
        **{"global": everyone},
    )
    if not body:
        refused.body = {}
    return refused


@dataclasses.dataclass
class Accident:
    """What goes wrong with the next call."""

    refused: RefusedError | None = None
    drop: bool = False
    garbage: bytes = b""
    lag: float = 0
    stall: float = 0
    """How long the answer stops after its first byte."""

    after: bool = False
    """Whether the server does its work before things go wrong."""


class FakeREST:
    """The server. Use it with `async with`, and give `url` to a client."""

    def __init__(self, seconds: float = 20) -> None:
        """Prepares the server.

        Args:
            seconds: After this time every task of the test is
                cancelled, so a test can fail but never hang.
        """
        self._seconds = seconds
        self._alarm: asyncio.TimerHandle | None = None
        self.calls: list[Call] = []
        self.accidents: collections.deque[Accident] = collections.deque()
        self._replies: collections.deque[web.Response] = collections.deque()
        self.too_many = 0
        """How many calls came too early and got a 429."""

        self.channels: dict[int, list[Json]] = collections.defaultdict(list)
        """The messages of each channel, oldest first."""

        self.pings: list[str] = []
        self.reactions: list[tuple[int, str]] = []
        self.commands: list[Any] = []
        """The commands that work everywhere.

        A test can put one of type 4 there, as Discord does for an app
        with an activity. An upload cannot leave it out.
        """

        self.answers: dict[str, Json] = {}
        """The first answer to each interaction, by its token."""

        self.interactions: dict[str, interactions_lib.FakeInteraction] = {}
        """What people did, by the token. `FakePerson` puts it here."""

        self.ended: set[str] = set()
        """The tokens of interactions that are older than 15 minutes."""

        self.public: list[str] = []
        """Every answer that the whole channel could read, even shortly."""

        self.typing: list[int] = []
        """The channels that showed "typing", one entry for each call."""

        self.permissions: dict[tuple[int, int], int] = {}
        """What someone may do, by the channel and the person."""

        self.places: dict[int, Json] = {}
        """What the server knows about each channel. See `add_channel`."""

        self.people: dict[int, Json] = {}
        """Everybody whom a bot can ask about, also from elsewhere."""

        self.roles: dict[tuple[int, int], Json] = {}
        """The roles, by the server and the role. See `add_role`."""

        self.direct: dict[int, int] = {}
        """The channel for direct messages with each person."""

        self.closed: set[int] = set()
        """The people who accept no direct messages."""

        self.webhook = webhooks_lib.FakeWebhook()
        """The webhook of `webhook_url`."""

        self.oauth = oauth_lib.FakeOAuth()
        """Discord's page for the login, and the tokens of people."""

        self.sessions_left: int | None = 999
        """How many new sessions the bot may start today."""

        self._limits: dict[tuple[str, str], RouteLimit] = {}
        self._recent: collections.deque[float] = collections.deque()
        self._ids = itertools.count(10_000)
        self._nonces: dict[str, Json] = {}
        self._runner: web.AppRunner | None = None
        self._port = 0  # The system picks a free one.

    async def __aenter__(self) -> Self:
        loop = asyncio.get_running_loop()
        self._alarm = loop.call_later(self._seconds, cancel_everything, loop)
        await self.come_back()
        return self

    async def __aexit__(self, *_: object) -> None:
        assert self._runner is not None
        assert self._alarm is not None
        self._alarm.cancel()
        await self._runner.cleanup()

    async def go_away(self) -> None:
        """Refuses every connection until `come_back`."""
        assert self._runner is not None
        await self._runner.cleanup()

    async def come_back(self) -> None:
        """Listens, always on the same port. It has forgotten nothing."""
        app = web.Application(client_max_size=30 * 1024 * 1024)
        app.router.add_route("*", "/{path:.*}", self._receive)
        self._runner = web.AppRunner(app, access_log=None)
        await self._runner.setup()
        site = web.TCPSite(
            self._runner, "127.0.0.1", self._port, reuse_address=True
        )
        await site.start()
        self._port = self._runner.addresses[0][1]

    @property
    def _origin(self) -> str:
        return f"http://127.0.0.1:{self._port}"

    @property
    def url(self) -> str:
        return f"{self._origin}/api/v10"

    @property
    def webhook_url(self) -> str:
        # Discord's own copy button leaves out the version.
        return f"{self._origin}/api/webhooks/77/{WEBHOOK_TOKEN}"

    def limit(
        self, method: str, path: str, *, size: int, seconds: float, name: str
    ) -> None:
        """Limits one kind of call. Equal names share one limit."""
        known = [one for one in self._limits.values() if one.name == name]
        self._limits[method, path] = (
            known[0] if known else RouteLimit(name, size, seconds)
        )

    def refuse_next(
        self, status: int, code: int = 0, message: str = "", **more: object
    ) -> None:
        self.accidents.append(
            Accident(refused=RefusedError(status, code, message, **more))
        )

    def pass_next(self) -> None:
        """Lets one call through, before the next accident."""
        self.accidents.append(Accident())

    def reply_next(self, *answers: object) -> None:
        """Prepares answers for the next calls, whatever they ask for.

        Each one is JSON, or bytes as they are. None is an empty 204.
        """
        for answer in answers:
            if answer is None:
                reply = web.Response(status=204)
            elif isinstance(answer, bytes):
                reply = web.Response(body=answer)
            else:
                reply = web.json_response(answer)
            self._replies.append(reply)

    def fail_next(self, status: int = 502, *, after: bool = False) -> None:
        refused = RefusedError(status, 0, "")
        refused.body = {}
        self.accidents.append(Accident(refused=refused, after=after))

    def slow_next(
        self, seconds: float, scope: str = "user", *, body: bool = True
    ) -> None:
        self.accidents.append(
            Accident(refused=too_fast(seconds, scope, body=body))
        )

    def drop_next(self, *, after: bool = False) -> None:
        self.accidents.append(Accident(drop=True, after=after))

    def lag_next(self, seconds: float, *, after: bool = False) -> None:
        """Makes the way to the server slow, or the way back."""
        self.accidents.append(Accident(lag=seconds, after=after))

    def stall_next(self, seconds: float) -> None:
        """Stops the next answer in the middle."""
        self.accidents.append(Accident(stall=seconds))

    def garble_next(self) -> None:
        self.accidents.append(Accident(garbage=b"no http at all\r\n\r\n"))

    def fill(
        self, channel_id: int, count: int, *, ids: Sequence[int] = ()
    ) -> None:
        """Puts old messages into a channel, numbered from 1.

        Args:
            channel_id: The channel.
            count: How many.
            ids: The ID of each one, if the test needs to know them.
        """
        for number in range(1, count + 1):
            message = self._message(channel_id, {"content": str(number)})
            if ids:
                message["id"] = str(ids[number - 1])
            self.channels[channel_id].append(message)

    def add_channel(
        self, channel_id: int, *, guild_id: int | None = 20, kind: int = 0
    ) -> None:
        """Makes a channel that a bot can ask about.

        Args:
            channel_id: The channel.
            guild_id: Its server. None is a direct message.
            kind: The number of its type, such as 12 for a private
                thread.
        """
        place: Json = {"id": str(channel_id), "type": kind, "name": "a"}
        if guild_id is not None:
            place["guild_id"] = str(guild_id)
        self.places[channel_id] = place

    def add_role(self, role_id: int, *, guild_id: int = 20) -> None:
        """Makes a role in a server that a bot can ask about."""
        role = {"id": str(role_id), "name": f"role{role_id}"}
        self.roles[guild_id, role_id] = role

    def post(
        self, channel_id: int, author: Json, text: str, files: Sequence[str]
    ) -> Json:
        """Puts a message of a person into a channel."""
        message = self._message(channel_id, {"content": text})
        message |= {
            "author": author,
            "attachments": [
                {"id": str(next(self._ids)), "filename": name, "size": 1}
                for name in files
            ],
        }
        self.channels[channel_id].append(message)
        return message

    async def _receive(self, request: web.Request) -> web.StreamResponse:
        call = await read(request)
        self.calls.append(call)
        accident = self.accidents.popleft() if self.accidents else Accident()
        headers: dict[str, str] = {}
        if accident.lag and not accident.after:
            await asyncio.sleep(accident.lag)
        try:
            if accident.refused and not accident.after:
                raise accident.refused
            if not (accident.drop or accident.garbage) or accident.after:
                self._check_caller(call)
                headers = self._check_limits(call)
                check_shapes(call)
                response = self._work(call)
            if accident.refused:
                raise accident.refused
        except RefusedError as refused:
            if refused.status == 429 and refused is not accident.refused:
                self.too_many += 1
            headers |= refused.headers
            if not refused.body:
                return web.Response(
                    status=refused.status,
                    headers=headers,
                    text="<html>An error page</html>",
                    content_type="text/html",
                )
            return web.json_response(
                refused.body, status=refused.status, headers=headers
            )
        if accident.drop or accident.garbage:
            assert request.transport is not None
            request.transport.write(accident.garbage)
            request.transport.close()
            return web.Response()
        if accident.lag and accident.after:
            await asyncio.sleep(accident.lag)
        response.headers.update(headers)
        if accident.stall:
            slow = web.StreamResponse(headers=headers)
            await slow.prepare(request)
            await slow.write(b"{")
            await asyncio.sleep(accident.stall)
            return slow
        return response

    def _check_caller(self, call: Call) -> None:
        if not re.match(
            r"DiscordBot \(https://\S+, [\w.]+\)", call.headers["User-Agent"]
        ):
            raise RefusedError(403, 0, "error code: 1010")
        needs_token = not re.match(
            r"/webhooks/\d+/|/interactions/|/oauth2/token", call.path
        )
        kind, _, token = call.headers.get("Authorization", "").partition(" ")
        if kind == "Bearer":
            allowed = self.oauth.find(token) is not None
        else:
            allowed = (kind, token) == ("Bot", TOKEN)
        if needs_token and not allowed:
            raise RefusedError(401, 0, "401: Unauthorized")

    def _check_limits(self, call: Call) -> dict[str, str]:
        headers: dict[str, str] = {}
        # The number in `/oauth2/` is no ID.
        kind = re.sub(r"(?<=/)\d+(?=/|$)", "{id}", call.path)
        if limit := self._limits.get((call.method, kind)):
            owner = "/".join(call.path.split("/")[:3])
            now = waiting.read_exact_time()
            fits, headers = limit.count(owner, now)
            if not fits:
                refused = too_fast(limit.ends[owner] - now, "user")
                refused.headers |= headers
                raise refused
        if not re.match(r"/webhooks/\d+/|/interactions/", call.path):
            while self._recent and self._recent[0] <= call.at - 1:
                self._recent.popleft()
            if len(self._recent) >= 50:
                raise too_fast(self._recent[0] + 1 - call.at, "global")
            self._recent.append(call.at)
        return headers

    def _work(self, call: Call) -> web.StreamResponse:
        if self._replies:
            return self._replies.popleft()
        for method, pattern, handler in ROUTES:
            match = re.fullmatch(pattern, call.path)
            if method == call.method and match:
                return handler(self, call, *match.groups())
        raise RefusedError(404, 0, "404: Not Found")

    def _give_token(self, call: Call) -> web.Response:
        basic = call.headers.get("Authorization", "")
        try:
            return web.json_response(self.oauth.give_token(call.fields, basic))
        except oauth_lib.NoTokenError as error:
            return web.json_response(error.body, status=error.status)

    def _revoke_token(self, call: Call) -> web.Response:
        self.oauth.revoke(call.fields, call.headers.get("Authorization", ""))
        return web.json_response({})

    def _show_permit(self, call: Call) -> web.Response:
        permit = self.oauth.find(call.headers["Authorization"].split()[1])
        assert permit is not None  # `_check_caller` has looked.
        return web.json_response({"scopes": permit.scopes})

    def _show_person(self, call: Call) -> web.Response:
        permit = self.oauth.find(call.headers["Authorization"].split()[1])
        if permit is None:
            return web.json_response(bot())
        if "identify" not in permit.scopes:
            raise RefusedError(403, 50026, "Missing required OAuth2 scope")
        hidden = set() if "email" in permit.scopes else {"email", "verified"}
        return web.json_response(
            {k: v for k, v in permit.user.items() if k not in hidden}
        )

    def _show_someone(self, call: Call, person: str) -> web.Response:
        found = self.people.get(int(person))
        if found is None:
            raise RefusedError(404, 10013, "Unknown User")
        return web.json_response(found)

    def _show_role(self, call: Call, guild: str, role: str) -> web.Response:
        found = self.roles.get((int(guild), int(role)))
        if found is None:
            raise RefusedError(404, 10011, "Unknown Role")
        return web.json_response(found)

    def _show_channel(self, call: Call, channel: str) -> web.Response:
        place = self.places.get(int(channel))
        if place is None:
            raise RefusedError(404, 10003, "Unknown Channel")
        return web.json_response(place)

    def _list_messages(self, call: Call, channel: str) -> web.Response:
        size = int(call.query.get("limit", "50"))
        if not 1 <= size <= 100:
            raise bad_form("limit", "Value should be between 1 and 100.")
        ends = call.query.keys() & {"before", "after", "around"}
        if len(ends) > 1:
            raise bad_form(min(ends), "These are mutually exclusive.")
        messages = self.channels[int(channel)]
        ids = [int(message["id"]) for message in messages]
        start = max(len(ids) - size, 0)
        if "before" in ends:
            place = bisect.bisect_left(ids, int(call.query["before"]))
            start = max(place - size, 0)
            size = min(size, place)
        elif "after" in ends:
            start = bisect.bisect_right(ids, int(call.query["after"]))
        elif "around" in ends:
            place = bisect.bisect_left(ids, int(call.query["around"]))
            start = max(place - size // 2, 0)
        # Whatever the question, the newest message comes first.
        return web.json_response(messages[start : start + size][::-1])

    def _create_message(self, call: Call, channel: str) -> web.Response:
        nonce = call.json.get("nonce")
        if call.json.get("enforce_nonce") and nonce in self._nonces:
            return web.json_response(self._nonces[nonce])
        for person, direct in self.direct.items():
            if direct == int(channel) and person in self.closed:
                raise RefusedError(
                    403, 50007, "Cannot send messages to this user"
                )
        asked = self._find_question(call.json, int(channel))
        message = self._store(call, int(channel), call.json)
        if asked is not None:
            message["type"] = 19
            message["message_reference"] = {"message_id": asked["id"]}
            allowed = call.json.get("allowed_mentions")
            if allowed is None or allowed.get("replied_user"):
                self.pings.append(f"replied:{asked['author']['id']}")
        if nonce:
            self._nonces[nonce] = message
        return web.json_response(message)

    def _find_question(self, data: Json, channel_id: int) -> Json | None:
        """Finds the message that this one replies to."""
        reference = data.get("message_reference")
        if reference is None:
            return None
        for message in self.channels[channel_id]:
            if message["id"] == reference["message_id"]:
                return message
        if reference.get("fail_if_not_exists", True):
            raise bad_form("message_reference", "Unknown message")
        return None

    def _store(self, call: Call, channel_id: int, data: Json) -> Json:
        check_message(call, data)
        self._ping(data)
        message = self._message(channel_id, data)
        message["attachments"] = self._attach(call, data, [])
        self.channels[channel_id].append(message)
        return message

    def _edit_message(
        self, call: Call, channel: str, wanted: str
    ) -> web.Response:
        for message in self.channels[int(channel)]:
            if message["id"] == wanted:
                return web.json_response(self._change(call, message))
        raise RefusedError(404, 10008, "Unknown Message")

    def _change(self, call: Call, message: Json) -> Json:
        data = call.json
        check_edit(data, message)
        self._ping(data)
        # Nobody can change who sees a message.
        hidden = message.get("flags", 0) & interactions_lib.EPHEMERAL
        for name in ("content", "embeds", "components", "flags"):
            if name in data:
                message[name] = data[name]
        if data.get("poll"):
            answers = enumerate(data["poll"]["answers"], 1)
            message["poll"] = data["poll"] | {
                "answers": [one | {"answer_id": n} for n, one in answers]
            }
        message["flags"] = hidden | (
            message.get("flags", 0) & ~interactions_lib.EPHEMERAL
        )
        message["content"] = message["content"] or ""
        message["attachments"] = self._attach(
            call, data, message.get("attachments", [])
        )
        check_message(call, message)
        return message

    def _show_message(
        self, call: Call, channel: str, wanted: str
    ) -> web.Response:
        for message in self.channels[int(channel)]:
            if message["id"] == wanted:
                return web.json_response(message)
        raise RefusedError(404, 10008, "Unknown Message")

    def _delete_message(
        self, call: Call, channel: str, wanted: str
    ) -> web.Response:
        messages = self.channels[int(channel)]
        left = [message for message in messages if message["id"] != wanted]
        if len(left) == len(messages):
            raise RefusedError(404, 10008, "Unknown Message")
        self.channels[int(channel)] = left
        return web.Response(status=204)

    def _delete_messages(self, call: Call, channel: str) -> web.Response:
        """Deletes all of them, or none if one breaks a rule."""
        wanted = call.json["messages"]
        if not 2 <= len(wanted) <= 100:
            raise RefusedError(400, 50016, "Must provide from 2 to 100")
        if len(set(wanted)) < len(wanted):
            raise bad_form("messages", "The set already contains this value")
        if min(map(int, wanted)) < waiting.make_id(days=14):
            raise RefusedError(
                400, 50034, "You can only bulk delete messages under 14 days"
            )
        # One that is not there does not matter.
        self.channels[int(channel)] = [
            message
            for message in self.channels[int(channel)]
            if message["id"] not in wanted
        ]
        return web.Response(status=204)

    def _set_exception(
        self, call: Call, channel: str, target: str
    ) -> web.Response:
        """Replaces what somebody may do in a channel."""
        place = self.places[int(channel)]
        old = place.setdefault("permission_overwrites", [])
        new = {"id": target, "allow": "0", "deny": "0"} | call.json
        place["permission_overwrites"] = [
            *(one for one in old if one["id"] != target),
            new,
        ]
        return web.Response(status=204)

    def _react(
        self, call: Call, channel: str, message: str, emoji: str
    ) -> web.Response:
        self.reactions.append((int(message), emoji))
        return web.Response(status=204)

    def _start_thread(
        self, call: Call, channel: str, message: str
    ) -> web.Response:
        return web.json_response(
            {
                "id": message,
                "type": 11,
                "name": call.json["name"],
                "parent_id": channel,
            }
        )

    def _start_post(self, call: Call, channel: str) -> web.Response:
        post = {"id": str(next(self._ids)), "type": 11, "parent_id": channel}
        self._store(call, int(post["id"]), call.json["message"])
        return web.json_response(post | {"name": call.json["name"]})

    def _type(self, call: Call, channel: str) -> web.Response:
        self.typing.append(int(channel))
        return web.Response(status=204)

    def _show_permissions(
        self, call: Call, channel: str, person: str
    ) -> web.Response:
        found = self.permissions.get((int(channel), int(person)))
        if found is None:
            raise RefusedError(404, 10007, "Unknown Member")
        return web.json_response({"permissions": str(found)})

    def _open_direct(self, call: Call) -> web.Response:
        person = int(call.json["recipient_id"])
        channel = self.direct.setdefault(person, next(self._ids))
        recipients = [{"id": str(person), "username": "ada"}]
        return web.json_response(
            {"id": str(channel), "type": 1, "recipients": recipients}
        )

    def _set_commands(self, call: Call, application: str) -> web.Response:
        for problem in interactions_lib.find_problems(call.json):
            raise bad_form(*problem)
        had_one, has_one = (
            any(one.get("type") == 4 for one in commands)
            for commands in (self.commands, call.json)
        )
        if had_one and not has_one:
            raise RefusedError(
                400,
                50240,
                "You cannot remove this app's Entry Point command in a bulk "
                "update operation. Please include the Entry Point command in "
                "your update request or delete it separately.",
            )
        self.commands = call.json
        return web.json_response(
            [one | {"id": str(next(self._ids))} for one in call.json]
        )

    def _show_commands(self, call: Call, application: str) -> web.Response:
        hidden = set()
        if call.query.get("with_localizations") != "true":
            hidden = {"name_localizations", "description_localizations"}
        return web.json_response(
            [
                {key: one[key] for key in one.keys() - hidden}
                for one in self.commands
            ]
        )

    def _ban(self, call: Call) -> web.Response:
        return web.Response(status=204)

    def _show_gateway(self, call: Call) -> web.Response:
        limit = {
            "total": 1000,
            "remaining": self.sessions_left,
            "reset_after": 14_400_000,
            "max_concurrency": 2,
        }
        return web.json_response(
            {
                "url": "wss://gateway.discord.gg",
                "shards": 2,
                "session_start_limit": limit,
            }
        )

    def _run_webhook(self, call: Call, owner: str, token: str) -> web.Response:
        if token in self.answers:
            self._check_token(token)
            first = self.answers[token]["message"]
            if first and first["flags"] & interactions_lib.LOADING:
                # "This endpoint will function as Edit Original
                # Interaction Response", and nobody can hide the text.
                return web.json_response(self._finish(call, first))
            message = self._store(call, 0, call.json)
            self._show(message)
            return web.json_response(message)
        self._check_webhook(token)
        data = dict(call.json)
        if call.query.get("with_components") != "true":
            data.pop("components", None)
        if "thread_name" in data and "thread_id" in call.query:
            raise RefusedError(400, 220002, "Cannot have both.")
        thread = call.query.get("thread_id", 0)
        if "thread_name" in data:
            thread = next(self._ids)
        message = self._store(call, int(thread), data)
        message["author"]["username"] = data.get("username", self.webhook.name)
        message["webhook_id"] = owner
        if call.query.get("wait") != "true" and not call.files:
            return web.Response(status=204)
        return web.json_response(message)

    def _check_webhook(self, token: str) -> None:
        if self.webhook.is_gone:
            raise RefusedError(404, 10015, "Unknown Webhook")
        if token != WEBHOOK_TOKEN:
            raise RefusedError(401, 50027, "Invalid Webhook Token")

    def _show_webhook(self, call: Call, owner: str, token: str) -> Any:
        self._check_webhook(token)
        return web.json_response(self.webhook.show(owner, token))

    def _change_webhook(self, call: Call, owner: str, token: str) -> Any:
        self._check_webhook(token)
        if problem := self.webhook.change(call.json):
            raise bad_form(*problem)
        return web.json_response(self.webhook.show(owner, token))

    def _delete_webhook(self, call: Call, owner: str, token: str) -> Any:
        self._check_webhook(token)
        self.webhook.is_gone = True
        return web.Response(status=204)

    def _find_sent(self, call: Call, owner: str, wanted: str) -> Json:
        """Finds a message of a webhook, in the thread that it named."""
        for message in self.channels[int(call.query.get("thread_id", 0))]:
            is_own = message.get("webhook_id") == owner
            if message["id"] == wanted and is_own:
                return message
        raise RefusedError(404, 10008, "Unknown Message")

    def _show_sent(
        self, call: Call, owner: str, token: str, wanted: str
    ) -> web.Response:
        if token in self.answers:
            return web.json_response(self._find_follow_up(token, wanted))
        self._check_webhook(token)
        return web.json_response(self._find_sent(call, owner, wanted))

    def _delete_sent(
        self, call: Call, owner: str, token: str, wanted: str
    ) -> web.Response:
        if token in self.answers:
            self.channels[0].remove(self._find_follow_up(token, wanted))
            return web.Response(status=204)
        self._check_webhook(token)
        message = self._find_sent(call, owner, wanted)
        self.channels[int(message["channel_id"])].remove(message)
        return web.Response(status=204)

    def _answer(
        self, call: Call, interaction: str, token: str
    ) -> web.Response:
        if token == "too-old":
            raise RefusedError(404, 10062, "Unknown interaction")
        if token in self.answers:
            raise RefusedError(
                400, 40060, "Interaction has already been acknowledged."
            )
        known = self.interactions.get(token)
        if known and (problem := known.find_problem(call.json)):
            raise RefusedError(*problem)
        kind, data = call.json["type"], call.json.get("data") or {}
        message = self._message(0, {"flags": data.get("flags", 0)})
        if kind in {4, 7}:
            if kind == 7:
                check_edit(data, {})
            check_message(call, data)
            self._ping(data)
            message = self._message(0, data)
            message["attachments"] = self._attach(call, data, [])
        if kind == 5:
            message["flags"] |= interactions_lib.LOADING
        if kind == 9:
            for problem in components_lib.find_form_problems(data):
                raise bad_form(*problem)
            message = None  # There is nothing that an edit could change.
        if known and known.message and kind in {6, 7}:
            changes = message if kind == 7 else {}
            message = known.message | changes | {"id": known.message["id"]}
        self.answers[token] = {"type": kind, "data": data, "message": message}
        if kind in {4, 5, 7}:
            self._show(message)
        return web.Response(status=204)

    def _edit_answer(self, call: Call, app: str, token: str) -> web.Response:
        message = self._find_answer(token)
        return web.json_response(self._finish(call, message))

    def _edit_follow_up(
        self, call: Call, app: str, token: str, wanted: str
    ) -> web.Response:
        if token not in self.answers:
            self._check_webhook(token)
            if call.query.get("with_components") != "true":
                call.json.pop("components", None)
            message = self._find_sent(call, app, wanted)
            return web.json_response(self._change(call, message))
        message = self._find_follow_up(token, wanted)
        return web.json_response(self._finish(call, message))

    def _show_answer(self, call: Call, app: str, token: str) -> web.Response:
        return web.json_response(self._find_answer(token))

    def _delete_answer(self, call: Call, app: str, token: str) -> web.Response:
        gone = self._find_answer(token)
        self.answers[token]["message"] = None
        # For a click, this is an older message in a channel.
        place = int(gone["channel_id"])
        self.channels[place] = [
            one for one in self.channels[place] if one["id"] != gone["id"]
        ]
        return web.Response(status=204)

    def _find_follow_up(self, token: str, wanted: str) -> Json:
        """Finds one more message that came after the first answer."""
        self._check_token(token)
        for message in self.channels[0]:
            if message["id"] == wanted:
                return message
        raise RefusedError(404, 10008, "Unknown Message")

    def _check_token(self, token: str) -> None:
        """Looks whether the bot may still answer with this token."""
        if token not in self.answers or token in self.ended:
            raise RefusedError(401, 50027, "Invalid Webhook Token")

    def _find_answer(self, token: str) -> Json:
        self._check_token(token)
        message = self.answers[token]["message"]
        if message is None:
            raise RefusedError(404, 10008, "Unknown Message")
        return message

    def _finish(self, call: Call, message: Json) -> Json:
        """Changes an answer. If the bot was thinking, that is over."""
        self._change(call, message)
        message["flags"] &= ~interactions_lib.LOADING
        self._show(message)
        return message

    def _show(self, message: Json) -> None:
        if not message["flags"] & interactions_lib.EPHEMERAL:
            self.public.append(message["content"])

    def _message(self, channel_id: int, data: Json) -> Json:
        return {
            "id": str(next(self._ids)),
            "channel_id": str(channel_id),
            "author": bot(),
            "content": data.get("content") or "",
            "embeds": data.get("embeds", []),
            "components": data.get("components", []),
            "flags": data.get("flags", 0),
            "tts": data.get("tts", False),
            "sticker_items": [
                {"id": sticker, "name": "Wave", "format_type": 1}
                for sticker in data.get("sticker_ids", [])
            ],
            "timestamp": "2026-12-26T12:00:00.000000+00:00",
        }

    def _attach(self, call: Call, data: Json, old: list[Json]) -> list[Json]:
        """Joins `attachments` with the files, by their numbers."""
        kept = {one["id"]: one for one in old}
        result = []
        wanted = data.get("attachments")
        if wanted is None:
            wanted = [*old, *({"id": n} for n in range(len(call.files)))]
        for one in wanted:
            if one["id"] in kept:
                result.append(kept[one["id"]])
                continue
            upload = call.files.get(f"files[{one['id']}]")
            if upload is None:
                raise bad_form("attachments", "Unknown attachment.")
            result.append(
                {
                    "id": str(next(self._ids)),
                    "filename": one.get("filename", upload.filename),
                    "description": one.get("description"),
                    "size": len(upload.data),
                    "url": "https://cdn.example/file",
                }
            )
        return result

    def _ping(self, data: Json) -> None:
        """Follows "Allowed Mentions Object" in Discord's documentation."""
        text = " ".join([data.get("content") or "", *texts_in(data)])
        allowed = data.get("allowed_mentions")
        if allowed is None:
            allowed = {"parse": ["users", "roles", "everyone"]}
        parse = allowed.get("parse", [])
        # The API description says "uniqueItems" for all three lists.
        for kind in ("parse", "users", "roles"):
            names = allowed.get(kind, [])
            if len(set(names)) < len(names):
                raise bad_form(f"allowed_mentions.{kind}", "Not unique.")
        for kind, pattern in {
            "users": r"<@(\d+)>",
            "roles": r"<@&(\d+)>",
        }.items():
            if kind in parse and allowed.get(kind):
                raise bad_form("allowed_mentions", "Mutually exclusive.")
            self.pings += [
                f"{kind}:{number}"
                for number in re.findall(pattern, text)
                if kind in parse or number in allowed.get(kind, [])
            ]
        if "everyone" in parse and re.search("@(everyone|here)", text):
            self.pings.append("everyone")


ROUTES: list[tuple[str, str, Any]] = [
    ("POST", r"/oauth2/token", FakeREST._give_token),
    ("POST", r"/oauth2/token/revoke", FakeREST._revoke_token),
    ("GET", r"/users/@me", FakeREST._show_person),
    ("GET", r"/users/(\d+)", FakeREST._show_someone),
    ("GET", r"/guilds/(\d+)/roles/(\d+)", FakeREST._show_role),
    ("GET", r"/oauth2/@me", FakeREST._show_permit),
    ("GET", r"/channels/(\d+)", FakeREST._show_channel),
    ("GET", r"/channels/(\d+)/messages", FakeREST._list_messages),
    ("POST", r"/channels/(\d+)/messages", FakeREST._create_message),
    ("GET", r"/channels/(\d+)/messages/(\d+)", FakeREST._show_message),
    ("PATCH", r"/channels/(\d+)/messages/(\d+)", FakeREST._edit_message),
    ("DELETE", r"/channels/(\d+)/messages/(\d+)", FakeREST._delete_message),
    (
        "POST",
        r"/channels/(\d+)/messages/bulk-delete",
        FakeREST._delete_messages,
    ),
    ("PUT", r"/channels/(\d+)/permissions/(\d+)", FakeREST._set_exception),
    (
        "PUT",
        r"/channels/(\d+)/messages/(\d+)/reactions/([^/]+)/@me",
        FakeREST._react,
    ),
    (
        "POST",
        r"/channels/(\d+)/messages/(\d+)/threads",
        FakeREST._start_thread,
    ),
    ("POST", r"/channels/(\d+)/threads", FakeREST._start_post),
    ("POST", r"/channels/(\d+)/typing", FakeREST._type),
    (
        "GET",
        r"/channels/(\d+)/permissions/member/(\d+)",
        FakeREST._show_permissions,
    ),
    ("POST", r"/users/@me/channels", FakeREST._open_direct),
    ("PUT", r"/applications/(\d+)/commands", FakeREST._set_commands),
    ("GET", r"/applications/(\d+)/commands", FakeREST._show_commands),
    ("PUT", r"/guilds/\d+/bans/\d+", FakeREST._ban),
    ("POST", r"/guilds/\d+/stickers", FakeREST._ban),
    ("GET", r"/gateway/bot", FakeREST._show_gateway),
    ("POST", r"/webhooks/(\d+)/([^/]+)", FakeREST._run_webhook),
    ("GET", r"/webhooks/(\d+)/([^/]+)", FakeREST._show_webhook),
    ("PATCH", r"/webhooks/(\d+)/([^/]+)", FakeREST._change_webhook),
    ("DELETE", r"/webhooks/(\d+)/([^/]+)", FakeREST._delete_webhook),
    (
        "GET",
        r"/webhooks/(\d+)/([^/]+)/messages/(\d+)",
        FakeREST._show_sent,
    ),
    (
        "DELETE",
        r"/webhooks/(\d+)/([^/]+)/messages/(\d+)",
        FakeREST._delete_sent,
    ),
    (
        "GET",
        r"/webhooks/(\d+)/([^/]+)/messages/@original",
        FakeREST._show_answer,
    ),
    (
        "PATCH",
        r"/webhooks/(\d+)/([^/]+)/messages/@original",
        FakeREST._edit_answer,
    ),
    (
        "PATCH",
        r"/webhooks/(\d+)/([^/]+)/messages/(\d+)",
        FakeREST._edit_follow_up,
    ),
    (
        "DELETE",
        r"/webhooks/(\d+)/([^/]+)/messages/@original",
        FakeREST._delete_answer,
    ),
    ("POST", r"/interactions/(\d+)/([^/]+)/callback", FakeREST._answer),
]


def cancel_everything(loop: asyncio.AbstractEventLoop) -> None:
    for task in asyncio.all_tasks(loop):
        task.cancel()


async def read(request: web.Request) -> Call:
    """Reads a request like a server that knows nothing of the client."""
    fields: dict[str, str] = {}
    files: dict[str, Upload] = {}
    at = waiting.read_exact_time()
    body: Any = None
    is_form = request.content_type == "multipart/form-data"
    if is_form:
        async for part in await request.multipart():
            data = bytes(await part.read())
            # A part with a file name is a file, whatever it holds.
            if part.filename is not None:
                kind = part.headers.get("Content-Type", "")
                files[part.name] = Upload(part.filename, data, kind)
            else:
                fields[part.name] = data.decode()
        body = msgspec.json.decode(fields.get("payload_json", "{}"))
    elif raw := await request.read():
        if request.content_type == "application/json":
            body = msgspec.json.decode(raw)
        elif request.content_type == "application/x-www-form-urlencoded":
            fields = dict(
                urllib.parse.parse_qsl(raw.decode(), strict_parsing=True)
            )
    return Call(
        method=request.method,
        path=request.path.removeprefix("/api/v10"),
        query=dict(request.query),
        headers=request.headers.copy(),
        json=body,
        files=files,
        fields=fields,
        raw_path=request.raw_path,
        at=at,
        is_form=is_form,
        pairs=list(request.query.items()),
    )


def bot() -> Json:
    return {"id": "1", "username": "phobos", "bot": True}


def bad_form(field: str, message: str) -> RefusedError:
    """Builds the nested error from "Error Messages"."""
    tree: Json = {"_errors": [{"code": "INVALID", "message": message}]}
    for name in reversed(field.split(".")):
        tree = {name: tree}
    return RefusedError(400, 50035, "Invalid Form Body", errors=tree)


def check_shapes(call: Call) -> None:
    """Refuses a value of the wrong kind, in every call."""
    # The words in these two belong to a game, and not to Discord.
    if not call.path.endswith(("/moderation-metadata", "/profile")):
        for problem in shapes.find_problems(call.json):
            raise bad_form(*problem)
    for problem in shapes.find_query_problems(call.pairs):
        raise bad_form(*problem)
    sticker = call.files.get("file")
    if sticker and call.path.endswith("/stickers"):
        # Its page does not say so, but Discord does. For the files of a
        # message, it looks into them instead.
        if sticker.content_type not in STICKERS:
            raise RefusedError(400, 50046, "Invalid Asset")


def check_message(call: Call, data: Json) -> None:
    """Refuses what Discord would refuse."""
    if data.get("flags", 0) & LAYOUT_FLAG:
        if data.get("content") or data.get("embeds") or data.get("poll"):
            raise bad_form("flags", "Not allowed with IS_COMPONENTS_V2.")
        if data.get("sticker_ids"):
            raise bad_form("sticker_ids", "Not allowed with a layout.")
    elif any(one["type"] != 1 for one in data.get("components") or []):
        raise bad_form("components.0.type", "Value must be one of (1,).")
    if len(data.get("content") or "") > 2000:
        raise bad_form("content", "Must be 2000 or fewer in length.")
    parts = data.get("components") or []
    for problem in components_lib.find_message_problems(parts):
        raise bad_form(*problem)
    if len(data.get("sticker_ids") or []) > 3:
        raise bad_form("sticker_ids", "Must be 3 or fewer in length.")
    names = ("content", "embeds", "components", "poll", "attachments")
    names += ("sticker_ids",)
    if not call.files and not any(data.get(name) for name in names):
        raise RefusedError(400, 50006, "Cannot send an empty message")


def check_edit(data: Json, message: Json) -> None:
    """Refuses what Discord would leave out without a word."""
    if data.get("flags", 0) & SILENT_FLAG:
        raise bad_form("flags", "An edit cannot be silent.")
    is_thinking = message.get("flags", 0) & interactions_lib.LOADING
    if data.get("poll") and not is_thinking:
        raise bad_form("poll", "Only a deferred answer can get one.")
    # "Edit Message": the fields that a layout cannot have "must have
    # their values reset to empty".
    if data.get("flags", 0) & LAYOUT_FLAG and message.get("sticker_items"):
        if data.get("sticker_ids") != []:
            raise bad_form("sticker_ids", "Must be reset for a layout.")
        message["sticker_items"] = []


def texts_in(data: Json) -> list[str]:
    """Finds the text of every text part, however deep."""
    found = [data["content"]] if data.get("type") == 10 else []
    for child in data.get("components") or []:
        found += texts_in(child)
    return found
