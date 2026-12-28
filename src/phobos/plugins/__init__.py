"""Whole features that load, unload and reload while the bot runs.

A `PluginManager` needs no bot, only the registries that you give it.
"""

from phobos.interactions import Context
from phobos.plugins.base import Plugin
from phobos.plugins.holders import FeatureHolder
from phobos.plugins.loading.collecting import LoadFunction
from phobos.plugins.managers import PluginManager
from phobos.plugins.running.turns import make_job_context
from phobos.plugins.scopes import Scope
from phobos.plugins.timers import SharedTimer

__all__ = [
    "Context",
    "FeatureHolder",
    "LoadFunction",
    "Plugin",
    "PluginManager",
    "Scope",
    "SharedTimer",
    "make_job_context",
]
