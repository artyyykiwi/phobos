"""What the tests of this folder share."""

import msgspec
import pytest

from models import recorder
from phobos import events
from phobos import models


@pytest.fixture
def client() -> recorder.Recorder:
    return recorder.Recorder()


@pytest.fixture
def read(client):
    """Reads the event with this name."""

    def read(name: str, data: object) -> events.Event:
        return events.decode(name, msgspec.json.encode(data), client=client)

    return read


@pytest.fixture
def decode(client):
    """Reads what a REST call has sent."""

    def decode(data: object, kind, guild_id: int | None = None):
        raw = msgspec.json.encode(data)
        return models.decode(raw, kind, client=client, guild_id=guild_id)

    return decode
