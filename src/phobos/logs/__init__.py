"""A readable log in the terminal, for bots and for parts of them."""

from phobos.logs.configuring import setup
from phobos.logs.formatting import Formatter
from phobos.logs.terminals import can_show_colors
from phobos.logs.terminals import is_terminal

__all__ = ["Formatter", "can_show_colors", "is_terminal", "setup"]
