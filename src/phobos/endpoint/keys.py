"""Finds out whether a request really comes from Discord."""

try:
    from nacl import bindings
    from nacl import exceptions
    from nacl import signing
except ImportError as error:
    raise ImportError(
        "phobos.endpoint needs the package pynacl. Install Phobos with its "
        "extra `http`."
    ) from error


class PublicKey:
    """The public key of a Discord application.

    It is no secret. It can check a signature, but it cannot make one.
    """

    def __init__(self, text: str) -> None:
        """Reads the key.

        Args:
            text: What the developer portal shows.

        Raises:
            ValueError: This cannot be a public key.
        """
        try:
            key = signing.VerifyKey(bytes.fromhex(text))
        except ValueError:
            key = None
        # Most keys with a typing mistake are no point on the curve.
        if key is None or not bindings.crypto_core_ed25519_is_valid_point(
            bytes(key)
        ):
            # The wrong text may be a token, so it is not shown.
            raise ValueError(
                "This is not the public key of an application. It has 64 "
                "characters, from 0 to 9 and from a to f. Copy it from the "
                "page General Information of your application on "
                "https://discord.com/developers/applications."
            )
        self._key = key

    def has_signed(
        self, body: bytes, *, signature: str, timestamp: str
    ) -> bool:
        """Whether Discord has signed exactly this.

        Args:
            body: What came, without any change.
            signature: What should prove it. This can be any text.
            timestamp: The time that is part of what was signed. This
                can be any text too.
        """
        try:
            self._key.verify(
                timestamp.encode() + body, bytes.fromhex(signature)
            )
        except (ValueError, exceptions.BadSignatureError):
            return False
        return True
