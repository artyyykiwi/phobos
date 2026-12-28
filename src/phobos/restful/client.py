"""The calls that a bot makes with its token."""

from collections.abc import AsyncGenerator, Sequence
import datetime
from typing import Final, Unpack, override

import msgspec

from phobos import layouts
from phobos import models
from phobos import permissions as permissions_lib
from phobos.restful import base
from phobos.restful import calls
from phobos.restful import entry_points
from phobos.restful import history as history_lib
from phobos.restful import routes
from phobos.restful import sending
from phobos.restful import uploads
from phobos.restful import values
from phobos.restful.methods import applications
from phobos.restful.methods import auto_moderation
from phobos.restful.methods import channels
from phobos.restful.methods import commands
from phobos.restful.methods import expressions
from phobos.restful.methods import guilds
from phobos.restful.methods import invites
from phobos.restful.methods import lobbies
from phobos.restful.methods import members
from phobos.restful.methods import messages
from phobos.restful.methods import moderation
from phobos.restful.methods import purchases
from phobos.restful.methods import roles
from phobos.restful.methods import scheduled_events
from phobos.restful.methods import templates
from phobos.restful.methods import threads
from phobos.restful.methods import users
from phobos.restful.methods import voice
from phobos.restful.methods import webhooks

_UNKNOWN_MESSAGE: Final = 10_008
"""Discord's code for a message that is not there, or not any more."""


class _MemberPermissions(models.Model, frozen=True, kw_only=True):
    """What Discord calls the permissions response."""

    permissions: permissions_lib.Permissions


class RESTClient(
    base.BotCaller,
    applications.ApplicationMethods,
    auto_moderation.AutoModerationMethods,
    channels.ChannelMethods,
    commands.CommandMethods,
    expressions.ExpressionMethods,
    guilds.GuildMethods,
    invites.InviteMethods,
    lobbies.LobbyMethods,
    members.MemberMethods,
    messages.MessageMethods,
    moderation.ModerationMethods,
    purchases.PurchaseMethods,
    roles.RoleMethods,
    scheduled_events.ScheduledEventMethods,
    sending.SendingMethods,
    templates.TemplateMethods,
    threads.ThreadMethods,
    users.UserMethods,
    voice.VoiceMethods,
    webhooks.WebhookMethods,
):
    """Discord's HTTP API, within its limits.

    Open it with `async with`. It needs no gateway connection.

    An ID is a plain number. Only inside an object of `phobos.models`,
    the type checkers want `models.Snowflake(5)`.

    An option that you leave out changes nothing, and None removes what
    is there. If your code decides that while it runs, give
    `msgspec.UNSET` for "leave it out":

        nick: restful.Maybe[str | None] = msgspec.UNSET
        if is_rude:
            nick = None
        await rest.modify_guild_member(1, 6, nick=nick, mute=True)
    """

    @property
    @override
    def _model_calls(self) -> models.ModelCalls:
        return self

    async def delete_message(self, channel_id: int, message_id: int) -> None:
        """Deletes a message."""
        route = routes.Route(
            "DELETE",
            f"/channels/{values.number(channel_id)}"
            f"/messages/{values.number(message_id)}",
        )
        await self._call(calls.Call(route=route, done_code=_UNKNOWN_MESSAGE))

    async def show_typing(self, channel_id: int) -> None:
        """Shows for ten seconds that the bot is typing."""
        await self.request(
            "POST", f"/channels/{values.number(channel_id)}/typing"
        )

    async def open_direct_message(self, user_id: int) -> models.Channel:
        """Returns the channel for direct messages with a person.

        It works for everybody, but `send` raises
        `errors.ForbiddenError` if the person accepts no messages.
        Discord may stop a bot that opens too many.
        """
        raw = await self._call(
            calls.Call(
                route=routes.Route("POST", "/users/@me/channels"),
                body=uploads.Body(
                    json={"recipient_id": models.Snowflake(user_id)}
                ),
                is_idempotent=True,
            )
        )
        return self._read(raw, models.Channel)

    async def fetch_permissions(
        self, channel_id: int, user_id: int
    ) -> permissions_lib.Permissions:
        """Returns what a member of a server may do in a channel.

        A thread has the permissions of its channel. In direct messages
        nobody has any, so do not ask for them there.
        """
        raw = await self.request(
            "GET",
            f"/channels/{values.number(channel_id)}"
            f"/permissions/member/{values.number(user_id)}",
        )
        return self._read(raw, _MemberPermissions).permissions

    async def react(
        self, channel_id: int, message_id: int, emoji: str
    ) -> None:
        """Adds a reaction.

        Args:
            channel_id: The channel of the message.
            message_id: The message.
            emoji: The emoji itself, or `<:name:id>` for one that a
                server made.
        """
        await self.request(
            "PUT",
            f"/channels/{values.number(channel_id)}"
            f"/messages/{values.number(message_id)}"
            f"/reactions/{values.emoji(emoji)}/@me",
        )

    async def start_thread(
        self,
        channel_id: int,
        message_id: int,
        name: str,
        *,
        auto_archive_duration: models.Maybe[
            models.ThreadAutoArchiveDuration
        ] = msgspec.UNSET,
        rate_limit_per_user: models.Maybe[int | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Channel:
        """Starts a thread under a message.

        The bot needs the permission CREATE_PUBLIC_THREADS.

        Args:
            channel_id: The channel of the message.
            message_id: The message. It can have only one thread.
            name: Up to 100 characters.
            auto_archive_duration: When it leaves the list, if nobody
                writes.
            rate_limit_per_user: Slow mode: how many seconds people wait
                between two messages, up to 21,600.
            reason: The text for the server's audit log.
        """
        return await self._ask(
            models.Channel,
            "POST",
            f"/channels/{values.number(channel_id)}"
            f"/messages/{values.number(message_id)}/threads",
            json=values.given(
                name=name,
                auto_archive_duration=auto_archive_duration,
                rate_limit_per_user=rate_limit_per_user,
            ),
            reason=reason,
        )

    async def start_forum_thread(
        self,
        channel_id: int,
        name: str,
        message: str | layouts.Embed | layouts.Message = "",
        *,
        stickers: Sequence[int] = (),
        applied_tags: models.Maybe[Sequence[int]] = msgspec.UNSET,
        auto_archive_duration: models.Maybe[
            models.ThreadAutoArchiveDuration
        ] = msgspec.UNSET,
        rate_limit_per_user: models.Maybe[int | None] = msgspec.UNSET,
        reason: str | None = None,
        **parts: Unpack[models.MessageParts],
    ) -> models.Channel:
        """Makes a post in a forum: a thread with its first message.

        The bot needs the permission SEND_MESSAGES.

        Args:
            channel_id: The forum.
            name: The title, up to 100 characters.
            message: The first message.
            stickers: The IDs of up to three stickers of the server. The
                text may be empty then.
            applied_tags: The IDs of up to five labels. Some forums want
                at least one.
            auto_archive_duration: When it leaves the list, if nobody
                writes.
            rate_limit_per_user: Slow mode: how many seconds people wait
                between two messages, up to 21,600.
            reason: The text for the server's audit log.
            **parts: What else belongs to the message. See `send`.

        Raises:
            errors.InvalidMessageError: Discord would refuse the
                message, so nothing was sent.
        """
        whole = uploads.prepare(
            message,
            parts,
            "applied_tags",
            "auto_archive_duration",
            "rate_limit_per_user",
            "reason",
            "stickers",
            call="start_forum_thread",
            stickers=stickers,
        )
        data = values.given(
            name=name,
            message=layouts.MessagePayload.new(whole, stickers=stickers),
            applied_tags=values.snowflakes(applied_tags),
            auto_archive_duration=auto_archive_duration,
            rate_limit_per_user=rate_limit_per_user,
        )
        raw = await self._call(
            calls.Call(
                route=routes.Route(
                    "POST", f"/channels/{values.number(channel_id)}/threads"
                ),
                body=uploads.Body.with_files(data, whole.files),
                reason=reason,
            )
        )
        return self._read(raw, models.Channel)

    def history(
        self,
        channel_id: int,
        *,
        before: int | datetime.datetime | None = None,
        after: int | datetime.datetime | None = None,
        most: int | None = None,
    ) -> AsyncGenerator[models.Message]:
        """Reads old messages, from the newest to the oldest.

        With `after`, it reads from the oldest to the newest instead,
        also when `before` is there too. It asks for the next page only
        when your loop gets there.

        Args:
            channel_id: The channel.
            before: Only messages that are older than this ID or time.
            after: Only messages that are newer than this ID. With a
                time, the messages of that moment come too.
            most: How many messages to read. Without it, all of them.

        Raises:
            ValueError: A time has no time zone.
        """
        return history_lib.walk(
            lambda query: self._read_messages(channel_id, query),
            before=before,
            after=after,
            most=most,
        )

    async def messages_around(
        self, channel_id: int, message_id: int, *, most: int = 50
    ) -> list[models.Message]:
        """Returns a message and its neighbours, the newest first.

        Args:
            channel_id: The channel.
            message_id: The message in the middle. If it is gone, its
                neighbours come without it.
            most: How many messages to return, up to 100.

        Raises:
            ValueError: `most` is not from 1 to 100.
        """
        return await history_lib.look_around(
            lambda query: self._read_messages(channel_id, query),
            message_id,
            most=most,
        )

    async def set_commands(
        self, application_id: int, payload: Sequence[object]
    ) -> None:
        """Replaces all commands of the bot with these.

        Only the command that opens the app's activity stays, because
        Discord takes no list without it. To change or remove it, use
        `edit_global_application_command` or
        `delete_global_application_command`.
        """
        await entry_points.replace_commands(self, application_id, payload)

    async def _read_messages(
        self, channel_id: int, query: calls.Query
    ) -> list[models.Message]:
        return await self._ask(
            list[models.Message],
            "GET",
            f"/channels/{values.number(channel_id)}/messages",
            query=query,
        )
