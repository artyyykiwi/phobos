"""Links that open something in Discord."""


def find_message(
    guild_id: int | None, channel_id: int, message_id: int
) -> str:
    """Builds the link to a message. Direct messages have no server."""
    place = "@me" if guild_id is None else int(guild_id)
    return (
        f"https://discord.com/channels/{place}"
        f"/{int(channel_id)}/{int(message_id)}"
    )


def find_invite(code: str) -> str:
    """Builds the link that someone opens to use an invite."""
    return f"https://discord.gg/{code}"
