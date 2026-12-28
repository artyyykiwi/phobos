"""One object of every class that can act."""

from typing import Any

import msgspec

from models import recorder
from phobos import events
from phobos import models

OWN_IDS = {
    10: ("guild_id",),
    11: ("channel_id",),
    12: ("user_id",),
    13: ("entitlement_id",),
    14: ("application_id",),
    15: ("message_id", "reply_to"),
    16: ("sound_id",),
    18: (
        "event_id",
        "integration_id",
        "role_id",
        "rule_id",
        "sticker_id",
        "webhook_id",
    ),
    "own-code": ("invite_code", "template_code"),
    "https://cdn.discordapp.com/attachments/1/2/cat.png": ("url",),
    "https://cdn.discordapp.com/emojis/18.webp": ("url",),
}
"""The IDs in the samples below, and where in a call each may go."""

SERVER = 10
CHANNEL = 11
PERSON = {"id": 12, "username": "ada"}

# How an object looks whose methods the tests call.
SAMPLES: dict[type, dict[str, object]] = {
    models.Attachment: {
        "id": 19,
        "url": "https://cdn.discordapp.com/attachments/1/2/cat.png",
    },
    models.Channel: {"id": CHANNEL},
    models.Entitlement: {"id": 13, "application_id": 14},
    models.Guild: {"id": SERVER},
    models.GuildTemplate: {"code": "own-code", "source_guild_id": SERVER},
    models.Invite: {"code": "own-code"},
    models.Member: {"user": PERSON},
    models.Message: {"id": 15, "channel_id": CHANNEL, "author": PERSON},
    models.SoundboardSound: {"sound_id": 16},
    models.StageInstance: {"id": 17, "channel_id": CHANNEL},
    models.User: PERSON,
    events.MessagePollVoteAdd: {
        "user_id": 12,
        "channel_id": CHANNEL,
        "message_id": 15,
        "answer_id": 1,
    },
}


def build(kind: type, client: recorder.Recorder) -> Any:
    """Makes an object of this class that can act."""
    fields: dict[str, object] = {"id": 18}
    for base, sample in SAMPLES.items():
        if issubclass(kind, base):
            fields = sample
    raw = msgspec.json.encode(fields)
    return models.decode(raw, kind, client=client, guild_id=SERVER)
