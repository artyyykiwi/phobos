"""What Discord keeps about one webhook."""

from collections.abc import Mapping
import dataclasses
from typing import Any


@dataclasses.dataclass
class FakeWebhook:
    """The webhook, for everyone who knows its token."""

    name: str = "Hook"
    avatar: str | None = None
    is_gone: bool = False

    def show(self, number: str, token: str) -> dict[str, Any]:
        """Returns it without its maker, as Discord does for a token."""
        return {
            "id": number,
            "type": 1,
            "channel_id": "5",
            "guild_id": "1",
            "name": self.name,
            "avatar": self.avatar,
            "token": token,
            "application_id": None,
        }

    def change(self, data: Mapping[str, Any]) -> tuple[str, str] | None:
        """Changes it, or returns the wrong field and the reason."""
        if data.keys() - {"name", "avatar"}:
            return "channel_id", "This needs the token of a bot."
        name = data.get("name", self.name)
        if not 1 <= len(name) <= 80:
            return "name", "Must be between 1 and 80 in length."
        self.name = name
        if "avatar" in data:
            self.avatar = "a1b2" if data["avatar"] else None
        return None
