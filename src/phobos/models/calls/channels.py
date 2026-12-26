"""What models ask about channels and threads."""

# ruff: noqa: ANN401
# For type checkers, `*_: Any, **options: Any` means any options.

from collections.abc import AsyncGenerator
from typing import Any, Protocol

from phobos.models.channels import channels as channels_lib
from phobos.models.channels import stages
from phobos.models.channels import thread_lists
from phobos.models.channels import threads
from phobos.models.channels import webhooks
from phobos.models.guilds import invites


class ChannelCalls(Protocol):
    """What models ask of Discord about channels and threads."""

    async def get_channel(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> channels_lib.Channel:
        """Returns a channel or a thread."""
        ...

    async def get_guild_channels(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> list[channels_lib.Channel]:
        """Returns the channels of a server that the bot can see."""
        ...

    async def create_guild_channel(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> channels_lib.Channel:
        """Makes a channel in a server."""
        ...

    async def modify_channel(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> channels_lib.Channel:
        """Changes a channel or a thread."""
        ...

    async def delete_channel(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> channels_lib.Channel:
        """Deletes a channel or a thread for good."""
        ...

    async def modify_guild_channel_positions(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Moves channels up, down or into another category."""
        ...

    async def edit_channel_permissions(
        self, channel_id: int, overwrite_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Sets what a role or a person may do in a channel."""
        ...

    async def delete_channel_permission(
        self, channel_id: int, overwrite_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Removes the exception for a role or a person in a channel."""
        ...

    async def follow_announcement_channel(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> channels_lib.FollowedChannel:
        """Sends the news of a channel to another channel too."""
        ...

    async def set_voice_channel_status(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Sets the line of text below a voice channel."""
        ...

    async def send_soundboard_sound(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Plays a sound of the soundboard in a call."""
        ...

    async def delete_invite(
        self, invite_code: str, /, *_: Any, **options: Any
    ) -> invites.Invite:
        """Deletes an invite, so that nobody can use it any more."""
        ...

    async def get_channel_invites(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> list[invites.Invite]:
        """Returns all invites to a channel of a server."""
        ...

    async def create_channel_invite(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> invites.Invite:
        """Makes an invite to a channel of a server."""
        ...

    async def start_thread_without_message(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> channels_lib.Channel:
        """Starts a thread that belongs to no message."""
        ...

    async def list_active_guild_threads(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> thread_lists.ThreadList:
        """Returns every thread of a server that is not put away."""
        ...

    def public_archived_threads(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> AsyncGenerator[channels_lib.Channel]:
        """Reads all old threads that everyone in a channel can see."""
        ...

    def private_archived_threads(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> AsyncGenerator[channels_lib.Channel]:
        """Reads all old private threads, also those without the bot."""
        ...

    async def join_thread(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Puts the bot into a thread."""
        ...

    async def leave_thread(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Takes the bot out of a thread."""
        ...

    async def add_thread_member(
        self, channel_id: int, user_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Puts someone into a thread."""
        ...

    async def remove_thread_member(
        self, channel_id: int, user_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Takes someone out of a thread."""
        ...

    async def list_thread_members(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> list[threads.ThreadMember]:
        """Returns who is in a thread."""
        ...

    async def create_stage_instance(
        self, /, *_: Any, **options: Any
    ) -> stages.StageInstance:
        """Opens a stage."""
        ...

    async def modify_stage_instance(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> stages.StageInstance:
        """Changes what an open stage is about."""
        ...

    async def delete_stage_instance(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Closes a stage."""
        ...

    async def create_webhook(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> webhooks.Webhook:
        """Makes a webhook, which can post without the bot."""
        ...

    async def get_channel_webhooks(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> list[webhooks.Webhook]:
        """Returns the webhooks of a channel."""
        ...

    async def modify_webhook(
        self, webhook_id: int, /, *_: Any, **options: Any
    ) -> webhooks.Webhook:
        """Changes a webhook."""
        ...

    async def delete_webhook(
        self, webhook_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Deletes a webhook for good."""
        ...

    async def start_forum_thread(
        self, channel_id: int, name: str, /, *_: Any, **options: Any
    ) -> channels_lib.Channel:
        """Makes a post in a forum: a thread with its first message."""
        ...
