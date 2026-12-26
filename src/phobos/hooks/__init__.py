"""Code around commands: checks, limits and your own hooks."""

from phobos.hooks.around import Hook
from phobos.hooks.around import hook
from phobos.hooks.checks import Check
from phobos.hooks.checks import Needs
from phobos.hooks.checks import guild_only
from phobos.hooks.limits import Cooldown
from phobos.hooks.limits import Key
from phobos.hooks.limits import Limit
from phobos.hooks.limits import by_channel
from phobos.hooks.limits import by_server
from phobos.hooks.limits import by_user
from phobos.hooks.limits import everyone

__all__ = [
    "Check",
    "Cooldown",
    "Hook",
    "Key",
    "Limit",
    "Needs",
    "by_channel",
    "by_server",
    "by_user",
    "everyone",
    "guild_only",
    "hook",
]
