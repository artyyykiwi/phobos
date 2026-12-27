"""What a tool shows that prints the variables of failed functions."""

import traceback


def show(error: BaseException) -> str:
    """Returns the variables of every function of Phobos in a traceback.

    Some log tools write them down, so nothing private may be there.
    """
    told = traceback.TracebackException.from_exception(
        error, capture_locals=True
    )
    assert told.__context__ is None
    return str([frame.locals for frame in told.stack if "src" in str(frame)])
