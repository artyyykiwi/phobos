"""Whole features that load, unload and reload while the bot runs.

A `PluginManager` needs no bot, only the registries that you give it.
"""

from phobos.plugins.base import Plugin
from phobos.plugins.holders import FeatureHolder
from phobos.plugins.loading.collecting import LoadFunction
from phobos.plugins.managers import PluginManager
from phobos.plugins.scopes import Scope

__all__ = [
    "FeatureHolder",
    "LoadFunction",
    "Plugin",
    "PluginManager",
    "Scope",
]
