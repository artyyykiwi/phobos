"""An async Discord framework whose parts also work alone.

This file imports nothing on purpose. Python runs it before every part,
so an import here would load for everyone. Import the part you need:
`from phobos import gateway`.
"""

__version__ = "0.0.2"
"""The same as in `pyproject.toml`. A test compares them."""
