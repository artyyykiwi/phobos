"""Explains what went wrong in the code of a plugin."""

from collections.abc import Generator
import contextlib

from phobos import errors


@contextlib.contextmanager
def explained(before: str = "", *, after: str = "") -> Generator[None]:
    """Turns every error in the block into one that names the plugin.

    Args:
        before: What stands before the text of the error.
        after: What stands behind it.

    Raises:
        errors.PluginError: Something went wrong.
    """
    try:
        yield
    except (Exception, SystemExit) as error:  # Any code can be in there.
        text = str(error)
        if not isinstance(error, errors.PhobosError):
            # A text such as "'count'" means nothing without its name.
            text = f"{type(error).__name__}: {text}"
        if not text.endswith((".", "?", "!")):
            text += "."
        raise errors.PluginError(f"{before}{text}{after}") from error
