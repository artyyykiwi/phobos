"""The calls about calls and stages."""

import datetime

import msgspec

from phobos import models
from phobos.restful import base
from phobos.restful import values


class VoiceMethods(base.Caller):
    """The calls about calls and stages."""

    async def list_voice_regions(self) -> list[models.VoiceRegion]:
        """Returns where calls can run.

        The IDs fit `rtc_region` of a channel.
        """
        return models.decode(
            await self.request("GET", "/voice/regions"),
            list[models.VoiceRegion],
        )

    async def get_current_user_voice_state(
        self, guild_id: int
    ) -> models.VoiceState:
        """Returns in which call the bot is, and whether it is muted.

        If it is in none, this raises `errors.NotFoundError`.
        """
        return models.decode(
            await self.request(
                "GET", f"/guilds/{guild_id:d}/voice-states/@me"
            ),
            models.VoiceState,
        )

    async def get_user_voice_state(
        self, guild_id: int, user_id: int
    ) -> models.VoiceState:
        """Returns in which call someone is, and whether they are muted.

        If they are in none, this raises `errors.NotFoundError`. The bot
        must be allowed to join that call.
        """
        return models.decode(
            await self.request(
                "GET", f"/guilds/{guild_id:d}/voice-states/{user_id:d}"
            ),
            models.VoiceState,
        )

    async def modify_current_user_voice_state(
        self,
        guild_id: int,
        *,
        channel_id: values.Maybe[int] = msgspec.UNSET,
        suppress: values.Maybe[bool] = msgspec.UNSET,
        request_to_speak_timestamp: values.Maybe[
            datetime.datetime | None
        ] = msgspec.UNSET,
    ) -> None:
        """Lets the bot speak on a stage, or ask for that.

        It must be on the stage already. To speak it needs MUTE_MEMBERS,
        and to ask it needs REQUEST_TO_SPEAK.

        Args:
            guild_id: The server.
            channel_id: The stage that the bot is on.
            suppress: Whether the bot only listens. False lets it speak.
            request_to_speak_timestamp: Raises the hand, with the time
                now or a later one. None takes the hand down.
        """
        await self.request(
            "PATCH",
            f"/guilds/{guild_id:d}/voice-states/@me",
            json=values.given(
                channel_id=values.snowflake(channel_id),
                suppress=suppress,
                request_to_speak_timestamp=request_to_speak_timestamp,
            ),
        )

    async def modify_user_voice_state(
        self,
        guild_id: int,
        user_id: int,
        *,
        channel_id: values.Maybe[int] = msgspec.UNSET,
        suppress: values.Maybe[bool] = msgspec.UNSET,
    ) -> None:
        """Lets someone speak on a stage, or sends them back.

        They must be on the stage already.

        The bot needs the permission MUTE_MEMBERS.

        Args:
            guild_id: The server.
            user_id: The person.
            channel_id: The stage that the person is on.
            suppress: Whether the person only listens. False lets them
                speak.
        """
        await self.request(
            "PATCH",
            f"/guilds/{guild_id:d}/voice-states/{user_id:d}",
            json=values.given(
                channel_id=values.snowflake(channel_id), suppress=suppress
            ),
        )

    async def create_stage_instance(
        self,
        *,
        channel_id: int,
        topic: str,
        privacy_level: values.Maybe[
            models.StageInstancePrivacyLevel
        ] = msgspec.UNSET,
        guild_scheduled_event_id: values.Maybe[int] = msgspec.UNSET,
        send_start_notification: values.Maybe[bool] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.StageInstance:
        """Opens a stage.

        The bot must be a moderator of it. For that it needs the
        permissions MANAGE_CHANNELS, MUTE_MEMBERS and MOVE_MEMBERS.
        Without `send_start_notification`, nobody gets a ping.

        Args:
            channel_id: The channel of the stage.
            topic: What people talk about, up to 120 characters.
            privacy_level: Who can see it. `GUILD_ONLY` without this.
            guild_scheduled_event_id: The planned event that starts with
                it.
            send_start_notification: Whether to ping `@everyone` in the
                server. The bot needs MENTION_EVERYONE for that.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "POST",
                "/stage-instances",
                json=values.given(
                    channel_id=values.snowflake(channel_id),
                    topic=topic,
                    privacy_level=privacy_level,
                    guild_scheduled_event_id=values.snowflake(
                        guild_scheduled_event_id
                    ),
                    send_start_notification=send_start_notification,
                ),
                reason=reason,
            ),
            models.StageInstance,
        )

    async def get_stage_instance(
        self, channel_id: int
    ) -> models.StageInstance:
        """Returns the open stage in a channel.

        If it is closed, this raises `errors.NotFoundError`.
        """
        return models.decode(
            await self.request("GET", f"/stage-instances/{channel_id:d}"),
            models.StageInstance,
        )

    async def modify_stage_instance(
        self,
        channel_id: int,
        *,
        topic: values.Maybe[str] = msgspec.UNSET,
        privacy_level: values.Maybe[
            models.StageInstancePrivacyLevel
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.StageInstance:
        """Changes what an open stage is about.

        The bot must be a moderator of it, as for
        `create_stage_instance`.

        Args:
            channel_id: The channel.
            topic: What people talk about, up to 120 characters.
            privacy_level: Who can see it.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "PATCH",
                f"/stage-instances/{channel_id:d}",
                json=values.given(topic=topic, privacy_level=privacy_level),
                reason=reason,
            ),
            models.StageInstance,
        )

    async def delete_stage_instance(
        self, channel_id: int, *, reason: str | None = None
    ) -> None:
        """Closes a stage. The channel itself stays.

        The bot must be a moderator of it, as for
        `create_stage_instance`.
        """
        await self.request(
            "DELETE", f"/stage-instances/{channel_id:d}", reason=reason
        )
