"""Phobos knows which intents bring an event."""

import pytest

from phobos import events
from phobos import intents

ALWAYS = {
    "APPLICATION_COMMAND_PERMISSIONS_UPDATE",
    "CHANNEL_INFO",
    "ENTITLEMENT_CREATE",
    "ENTITLEMENT_DELETE",
    "ENTITLEMENT_UPDATE",
    "GUILD_MEMBERS_CHUNK",
    "GUILD_MEMBER_UPDATE",  # Of the bot itself.
    "INTERACTION_CREATE",
    "RATE_LIMITED",
    "READY",
    "RESUMED",
    "SOUNDBOARD_SOUNDS",
    "SUBSCRIPTION_CREATE",
    "SUBSCRIPTION_DELETE",
    "SUBSCRIPTION_UPDATE",
    "USER_UPDATE",
    "VOICE_SERVER_UPDATE",
}
"""Events that Discord's list of intents does not have."""

Wanted = intents.Intents


@pytest.mark.parametrize("name", events.KINDS)
def test_every_event_needs_an_intent_or_always_comes(name) -> None:
    needs_none = not intents.find_intents(name)

    assert needs_none == (name in ALWAYS)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("GUILD_CREATE", Wanted.GUILDS),
        ("GUILD_MEMBER_ADD", Wanted.GUILD_MEMBERS),
        ("VOICE_STATE_UPDATE", Wanted.GUILD_VOICE_STATES),
        # Direct messages come with an intent of their own.
        ("MESSAGE_CREATE", Wanted.GUILD_MESSAGES | Wanted.DIRECT_MESSAGES),
        # Discord never deletes many direct messages at once.
        ("MESSAGE_DELETE_BULK", Wanted.GUILD_MESSAGES),
        ("CHANNEL_PINS_UPDATE", Wanted.GUILDS | Wanted.DIRECT_MESSAGES),
        ("THREAD_MEMBERS_UPDATE", Wanted.GUILDS | Wanted.GUILD_MEMBERS),
        ("PRESENCE_UPDATE", Wanted.GUILD_PRESENCES),
        (
            "TYPING_START",
            Wanted.GUILD_MESSAGE_TYPING | Wanted.DIRECT_MESSAGE_TYPING,
        ),
        ("BRAND_NEW", Wanted(0)),
        ("MESSAGE", Wanted(0)),
    ],
)
def test_one_of_these_intents_brings_the_event(name, expected) -> None:
    assert intents.find_intents(name) == expected
