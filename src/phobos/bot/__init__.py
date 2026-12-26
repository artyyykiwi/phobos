"""A whole bot in one object. Every part of it also works alone."""

from phobos.bot.bots import Bot
from phobos.bot.lifetimes import Gateway
from phobos.bot.lifetimes import PrepareFunction

__all__ = ["Bot", "Gateway", "PrepareFunction"]
