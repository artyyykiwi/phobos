"""Every error that Phobos raises on purpose."""


class PhobosError(Exception):
    """The base of all Phobos errors."""


class DecodeError(PhobosError):
    """Discord sent something that Phobos cannot read."""
