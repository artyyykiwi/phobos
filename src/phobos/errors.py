"""Every error that Phobos raises on purpose."""


class PhobosError(Exception):
    """The base of all Phobos errors."""


class DecodeError(PhobosError):
    """Discord sent something that Phobos cannot read."""


class NotConnectedError(PhobosError):
    """A client is used outside its `async with` block."""


class AlreadyUsedError(PhobosError):
    """A client that works only once is used again."""


class PayloadTooLargeError(PhobosError):
    """Discord would refuse something because of its size."""


class GatewayClosedError(PhobosError):
    """Discord closed the gateway, and connecting again cannot help."""

    def __init__(self, code: int, reason: str) -> None:
        """Keeps the code, so that nobody has to read the text."""
        super().__init__(f"Discord closed the gateway with {code}. {reason}")
        self.code = code
