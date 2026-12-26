"""The web addresses of the pictures that Discord keeps."""

from typing import Final

HOST: Final = "https://cdn.discordapp.com"

_SMALLEST = 16
_LARGEST = 4096


def find_image(folder: str, name: str) -> str:
    """Builds the address of a picture.

    Args:
        folder: Where it is, such as `avatars/80351110224678912`.
        name: The name that Discord gave it. A moving picture starts
            with `a_`.
    """
    if name.startswith("a_"):
        # Discord advises against GIF, because a picture that was
        # uploaded as WebP does not become a good one.
        return f"{HOST}/{folder}/{name}.webp?animated=true"
    return f"{HOST}/{folder}/{name}.png"


def with_size(url: str, size: int) -> str:
    """Asks Discord for a picture in another size.

    A sticker and the default picture of someone without their own
    always have the same size.

    Args:
        url: An address such as `user.avatar_url`.
        size: The width and height. 16, 32, 64 and so on up to 4096.

    Raises:
        ValueError: Discord does not have this size.
    """
    if not _SMALLEST <= size <= _LARGEST or size & (size - 1):
        raise ValueError(
            f"Discord has no pictures of size {size}. "
            f"Use 16, 32, 64, 128, 256, 512, 1024, 2048 or 4096."
        )
    return f"{url}{'&' if '?' in url else '?'}size={size}"
