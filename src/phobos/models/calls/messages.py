"""What models ask about messages."""

# ruff: noqa: ANN401
# For type checkers, `*_: Any, **options: Any` means any options.

from collections.abc import AsyncGenerator
from typing import Any, Protocol

from phobos.models.channels import channels as channels_lib
from phobos.models.messages import messages as messages_lib
from phobos.models.messages import pins
from phobos.models.users import users as users_lib


class MessageCalls(Protocol):
    """What models ask of Discord about messages."""

    async def get_channel_message(
        self, channel_id: int, message_id: int, /, *_: Any, **options: Any
    ) -> messages_lib.Message:
        """Returns one message."""
        ...

    async def crosspost_message(
        self, channel_id: int, message_id: int, /, *_: Any, **options: Any
    ) -> messages_lib.Message:
        """Publishes a message to all channels that follow this one."""
        ...

    async def bulk_delete_messages(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Deletes many messages of a server at once, for good."""
        ...

    def channel_pins(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> AsyncGenerator[pins.MessagePin]:
        """Reads everything that is pinned to a channel."""
        ...

    async def pin_message(
        self, channel_id: int, message_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Pins a message to its channel."""
        ...

    async def unpin_message(
        self, channel_id: int, message_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Takes the pin off a message."""
        ...

    def reactions(
        self,
        channel_id: int,
        message_id: int,
        emoji: str,
        /,
        *_: Any,
        **options: Any,
    ) -> AsyncGenerator[users_lib.User]:
        """Reads everyone who reacted to a message with one emoji."""
        ...

    async def delete_own_reaction(
        self,
        channel_id: int,
        message_id: int,
        emoji: str,
        /,
        *_: Any,
        **options: Any,
    ) -> None:
        """Takes back a reaction of the bot."""
        ...

    async def delete_user_reaction(
        self,
        channel_id: int,
        message_id: int,
        emoji: str,
        user_id: int,
        /,
        *_: Any,
        **options: Any,
    ) -> None:
        """Removes the reaction of one person."""
        ...

    async def delete_all_reactions_for_emoji(
        self,
        channel_id: int,
        message_id: int,
        emoji: str,
        /,
        *_: Any,
        **options: Any,
    ) -> None:
        """Removes one emoji from a message, whoever chose it."""
        ...

    async def delete_all_reactions(
        self, channel_id: int, message_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Removes every reaction from a message."""
        ...

    def answer_voters(
        self,
        channel_id: int,
        message_id: int,
        answer_id: int,
        /,
        *_: Any,
        **options: Any,
    ) -> AsyncGenerator[users_lib.User]:
        """Reads everyone who chose one answer of a poll."""
        ...

    async def end_poll(
        self, channel_id: int, message_id: int, /, *_: Any, **options: Any
    ) -> messages_lib.Message:
        """Ends a poll of the bot now."""
        ...

    async def send(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> messages_lib.Message:
        """Sends text, embeds, files, a poll or a layout."""
        ...

    async def edit_message(
        self, channel_id: int, message_id: int, /, *_: Any, **options: Any
    ) -> messages_lib.Message:
        """Changes a message into another one."""
        ...

    async def delete_message(
        self, channel_id: int, message_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Deletes a message."""
        ...

    async def show_typing(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Shows for ten seconds that the bot is typing."""
        ...

    async def open_direct_message(
        self, user_id: int, /, *_: Any, **options: Any
    ) -> channels_lib.Channel:
        """Returns the channel for direct messages with a person."""
        ...

    async def react(
        self,
        channel_id: int,
        message_id: int,
        emoji: str,
        /,
        *_: Any,
        **options: Any,
    ) -> None:
        """Adds a reaction."""
        ...

    async def start_thread(
        self,
        channel_id: int,
        message_id: int,
        name: str,
        /,
        *_: Any,
        **options: Any,
    ) -> channels_lib.Channel:
        """Starts a thread under a message."""
        ...

    def history(
        self, channel_id: int, /, *_: Any, **options: Any
    ) -> AsyncGenerator[messages_lib.Message]:
        """Reads old messages, from the newest to the oldest."""
        ...

    async def download(self, url: str, /, *_: Any, **options: Any) -> bytes:
        """Loads a file from Discord."""
        ...

    async def messages_around(
        self, channel_id: int, message_id: int, /, *_: Any, **options: Any
    ) -> list[messages_lib.Message]:
        """Returns a message and its neighbours."""
        ...
