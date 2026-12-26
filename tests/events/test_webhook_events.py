"""What Discord sends to a web server has classes too."""

import json

import msgspec
import pytest

from events import test_every_event as gateway_events
from phobos import errors
from phobos import events
from phobos import listeners
from phobos import models
from phobos import plugins

# The table "Event Types" in Discord's documentation, without
# QUEST_USER_ENROLLMENT. No app can receive that one, and nothing says
# what is in it.
NAMES = frozenset(
    """
    APPLICATION_AUTHORIZED APPLICATION_DEAUTHORIZED
    ENTITLEMENT_CREATE ENTITLEMENT_UPDATE ENTITLEMENT_DELETE
    LOBBY_MESSAGE_CREATE LOBBY_MESSAGE_UPDATE LOBBY_MESSAGE_DELETE
    GAME_DIRECT_MESSAGE_CREATE GAME_DIRECT_MESSAGE_UPDATE
    GAME_DIRECT_MESSAGE_DELETE
    """.split()
)

ADA = {"id": "100", "username": "ada"}
ENTITLEMENT = {
    "application_id": "1234560123453231555",
    "consumed": False,
    "deleted": False,
    "id": "1234505980407808808",
    "promotion_id": None,
    "sku_id": "123489045643835123",
    "type": 4,
    "user_id": "111178765189277770",
}
LOBBY_MESSAGE = {
    "id": "1397729799727878254",
    "type": 0,
    "content": "welcome to the party!",
    "lobby_id": "1397729744753266719",
    "channel_id": "1397729744753266719",
    "author": ADA,
    "metadata": {"mood": "good"},
    "flags": 65536,
    "application_id": "1234567765431056709",
}
DIRECT_MESSAGE = {
    "id": "1405614357781545021",
    "type": 0,
    "content": "get in friend, we're going raiding",
    "channel_id": "1405604229820715098",
    "author": ADA,
    "timestamp": "2025-08-14T18:09:37.947000+00:00",
    "application_id": "1234567765431056709",
    "flags": 0,
    "attachments": [],
    "components": [],
}

# The examples in Discord's documentation. Only `gift_code_flags` is not
# here, because no page says what it is.
FULL = {
    "APPLICATION_AUTHORIZED": {
        "integration_type": 0,
        "scopes": ["bot", "applications.commands"],
        "user": ADA,
        "guild": {"id": "1", "name": "Home"},
    },
    "APPLICATION_DEAUTHORIZED": {"user": ADA},
    "ENTITLEMENT_CREATE": ENTITLEMENT,
    "ENTITLEMENT_UPDATE": ENTITLEMENT,
    "ENTITLEMENT_DELETE": ENTITLEMENT | {"deleted": True},
    "LOBBY_MESSAGE_CREATE": LOBBY_MESSAGE,
    "LOBBY_MESSAGE_UPDATE": LOBBY_MESSAGE
    | {
        "edited_timestamp": "2025-08-05T20:39:19.557970+00:00",
        "timestamp": "2025-08-05T20:38:43.660000+00:00",
    },
    "LOBBY_MESSAGE_DELETE": {
        "id": "1402406637632884857",
        "lobby_id": "1402399883394285659",
    },
    "GAME_DIRECT_MESSAGE_CREATE": DIRECT_MESSAGE,
    "GAME_DIRECT_MESSAGE_UPDATE": {
        "id": "1405591838810706081",
        "content": "almost ready to queue?",
        "channel_id": "1404960877324533784",
        "author": ADA,
        "recipient_id": "1404960877324533784",
    },
    "GAME_DIRECT_MESSAGE_DELETE": DIRECT_MESSAGE,
}


def read(name: str) -> events.Event:
    return events.decode(name, msgspec.json.encode(FULL[name]))


def test_every_event_for_a_web_server_has_a_class() -> None:
    assert set(events.WEBHOOK_KINDS) == NAMES == set(FULL)
    for name, kind in events.WEBHOOK_KINDS.items():
        assert events.name_of(kind) == name
        assert kind.__name__ == name.title().replace("_", "")
        assert getattr(events, kind.__name__) is kind
        # The same event has the same class, whichever way it came.
        assert events.KINDS.get(name, kind) is kind


@pytest.mark.parametrize("name", sorted(NAMES))
def test_a_full_event_loses_nothing(name) -> None:
    event = read(name)

    assert type(event) is events.WEBHOOK_KINDS[name]
    written = json.loads(models.encode(event))
    assert list(gateway_events.find_losses(FULL[name], written)) == []


def test_an_authorized_app_knows_its_new_server() -> None:
    server = read("APPLICATION_AUTHORIZED")
    person = events.decode(
        "APPLICATION_AUTHORIZED",
        msgspec.json.encode({"user": ADA, "scopes": ["identify", "new"]}),
    )

    assert server.scopes == (
        models.OAuth2Scope.BOT,
        models.OAuth2Scope.APPLICATIONS_COMMANDS,
    )
    kinds = models.ApplicationIntegrationType
    assert server.integration_type is kinds.GUILD_INSTALL
    assert server.guild_id == 1
    # An event from 2030 may have a scope that nobody knows today.
    assert person.scopes == ("identify", "new")
    assert person.guild_id is None
    assert person.integration_type is None


async def test_every_style_can_hear_them() -> None:
    heard = []

    def method(name):
        async def hear(self, event) -> None:
            heard.append(events.name_of(type(event)))

        return hear

    methods = {f"on_{name.lower()}": method(name) for name in NAMES}
    everything = type("Everything", (listeners.NamedListener,), methods)
    dispatcher = listeners.Dispatcher()
    dispatcher.add_listener(everything())

    @dispatcher.listen(events.LobbyMessageEvent)
    async def in_lobby(event: events.LobbyMessageEvent) -> None:
        heard.append(event.lobby_id)

    @dispatcher.listen(events.GameDirectMessageEvent)
    async def direct(event: events.GameDirectMessageEvent) -> None:
        heard.append(event.author)

    for name in NAMES:
        dispatcher.dispatch(read(name))
    await dispatcher.finish()

    assert {each for each in heard if isinstance(each, str)} == NAMES
    assert len(heard) == len(NAMES) + 6


async def test_a_plugin_must_mark_them_like_every_other_event() -> None:
    class Shop(plugins.Plugin):
        name = "shop"

        async def on_application_authorized(self, event) -> None: ...

    with pytest.raises(errors.PluginError, match="nobody calls it"):
        Shop().validate()
