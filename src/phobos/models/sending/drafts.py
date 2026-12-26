"""What people prepare before they send it.

The classes behind these lie in `phobos.layouts`, which knows how they
have to look. Here is only what the methods of models need to name.
"""

from phobos.models.basics import base


class Draft(base.Model, frozen=True, kw_only=True):
    """A message that is not sent yet. Write a `layouts.Message`."""


class Upload(base.Model, frozen=True, kw_only=True):
    """A file that is not sent yet. Write a `layouts.File`."""
