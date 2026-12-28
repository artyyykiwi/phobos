"""Code around commands and buttons: checks, limits and your own hooks.

It also holds what `commands` and `components` have in common.
"""

from phobos.hooks.around import Hook
from phobos.hooks.around import hook
from phobos.hooks.checks import BotNeeds
from phobos.hooks.checks import Check
from phobos.hooks.checks import HasRole
from phobos.hooks.checks import Needs
from phobos.hooks.checks import OnlyFor
from phobos.hooks.checks import guild_only
from phobos.hooks.limits import Cooldown
from phobos.hooks.limits import Key
from phobos.hooks.limits import Limit
from phobos.hooks.limits import by_channel
from phobos.hooks.limits import by_server
from phobos.hooks.limits import by_user
from phobos.hooks.limits import everyone
from phobos.hooks.registries import Registry
from phobos.hooks.registries import RegistrySettings
from phobos.hooks.rules import check_list
from phobos.hooks.rules import check_methods
from phobos.hooks.rules import check_needs
from phobos.hooks.rules import check_spelling
from phobos.hooks.rules import check_surroundings
from phobos.hooks.surroundings import Surroundings
from phobos.hooks.surroundings import Tracker
from phobos.hooks.usable import BaseSettings
from phobos.hooks.usable import ErrorFunction
from phobos.hooks.usable import FunctionBased
from phobos.hooks.usable import Named
from phobos.hooks.usable import Usable

__all__ = [
    "BaseSettings",
    "BotNeeds",
    "Check",
    "Cooldown",
    "ErrorFunction",
    "FunctionBased",
    "HasRole",
    "Hook",
    "Key",
    "Limit",
    "Named",
    "Needs",
    "OnlyFor",
    "Registry",
    "RegistrySettings",
    "Surroundings",
    "Tracker",
    "Usable",
    "by_channel",
    "by_server",
    "by_user",
    "check_list",
    "check_methods",
    "check_needs",
    "check_spelling",
    "check_surroundings",
    "everyone",
    "guild_only",
    "hook",
]
