"""Every size limit of a message, in one place.

They come from Discord's pages on messages, components and polls, and
from its API description. They change from time to time.
"""

from typing import Final

CONTENT: Final = 2_000
FILES: Final = 10
FILE_DESCRIPTION: Final = 1_024
MENTIONED_ROLES: Final = 100
MENTIONED_PEOPLE: Final = 100

EMBEDS: Final = 10
EMBEDS_TOGETHER: Final = 6_000
EMBED_TITLE: Final = 256
EMBED_DESCRIPTION: Final = 4_096
EMBED_AUTHOR: Final = 256
EMBED_FOOTER: Final = 2_048
EMBED_FIELDS: Final = 25
FIELD_NAME: Final = 256
FIELD_VALUE: Final = 1_024

LAYOUT_PARTS: Final = 40
LAYOUT_TEXT: Final = 4_000
SECTION_TEXTS: Final = 3
GALLERY_PICTURES: Final = 10
PICTURE_DESCRIPTION: Final = 1_024

ROWS: Final = 5
ROW_PARTS: Final = 5
BUTTON_DATA: Final = 100
BUTTON_LABEL: Final = 80
BUTTON_LINK: Final = 512

POLL_QUESTION: Final = 300
POLL_ANSWERS: Final = 10
POLL_ANSWER: Final = 55
POLL_HOURS: Final = 32 * 24
