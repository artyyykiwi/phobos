"""Short ways to say what the bot does, and what they refuse."""

import pytest

import fake_discord
from phobos import gateway
from phobos import intents
from phobos import models
from phobos import sharding

IDLE = models.Status.IDLE
ActivityType = models.ActivityType

NAMED = {
    "playing": ActivityType.PLAYING,
    "watching": ActivityType.WATCHING,
    "listening": ActivityType.LISTENING,
    "competing": ActivityType.COMPETING,
}


@pytest.mark.parametrize(("name", "kind"), NAMED.items())
def test_each_word_makes_a_presence(name, kind) -> None:
    make = getattr(gateway, name)

    assert make("chess") == gateway.Presence(
        activity=models.Activity(name="chess", type=kind)
    )
    assert make("chess", status=IDLE).status == IDLE


def test_a_stream_has_its_address() -> None:
    url = "https://twitch.tv/ada"

    assert gateway.streaming("chess", url=url, status=IDLE) == (
        gateway.Presence(
            status=IDLE,
            activity=models.Activity(
                name="chess", type=ActivityType.STREAMING, url=url
            ),
        )
    )
    with pytest.raises(ValueError, match="needs a `url`"):
        gateway.streaming("chess", url="https://example.com")


def test_a_saying_is_only_a_text() -> None:
    assert gateway.saying("Counting ants", status=IDLE) == gateway.Presence(
        status=IDLE,
        activity=models.Activity(
            type=ActivityType.CUSTOM, state="Counting ants"
        ),
    )


def test_every_activity_type_has_its_word() -> None:
    words = {*NAMED, "streaming", "saying"}

    assert len(words) == len(ActivityType)
    assert words <= set(gateway.__all__)


@pytest.mark.parametrize("wrong", ["", " ", None, 5])
def test_a_presence_without_a_text_raises(wrong) -> None:
    with pytest.raises(ValueError, match="needs a name"):
        gateway.playing(wrong)
    with pytest.raises(ValueError, match="`state`"):
        gateway.saying(wrong)


def test_a_text_is_no_activity() -> None:
    with pytest.raises(ValueError) as caught:
        gateway.Presence(activity="chess")

    assert str(caught.value) == (
        "activity= must be a models.Activity, but it is str. "
        'gateway.playing("chess") makes the whole presence.'
    )


@pytest.mark.parametrize("wrong", ["away", "Idle", None, 5, ["idle"]])
def test_an_unknown_status_raises(wrong) -> None:
    with pytest.raises(ValueError, match=r"such as models\.Status\.IDLE"):
        gateway.playing("chess", status=wrong)


def test_the_text_of_a_status_still_works() -> None:
    # It did in the first versions, and it is what Discord wants.
    assert gateway.Presence(status="idle").status == IDLE


WRONG = ["chess", models.Activity(name="chess"), models.Status.IDLE, 5]


@pytest.mark.parametrize("wrong", WRONG)
def test_no_client_takes_something_else(wrong) -> None:
    more = {"intents": intents.Intents.GUILDS, "presence": wrong}
    with pytest.raises(ValueError, match=r"gateway\.playing\(\.\.\.\)"):
        gateway.GatewayClient("fake", **more)
    with pytest.raises(ValueError, match=r"gateway\.playing\(\.\.\.\)"):
        sharding.ShardedGateway("fake", count=2, **more)


@pytest.mark.parametrize("wrong", [*WRONG, None])
async def test_a_wrong_change_raises_and_changes_nothing(wrong) -> None:
    async with (
        fake_discord.FakeGateway() as discord,
        gateway.GatewayClient(
            discord.token,
            intents=intents.Intents.GUILDS,
            url=discord.url,
            presence=gateway.playing("chess"),
        ) as client,
    ):
        with pytest.raises(ValueError, match=r"gateway\.playing\(\.\.\.\)"):
            await client.update_presence(wrong)
        await anext(client)
        assert client.is_connected
    shown = discord.session.identify["presence"]
    assert shown["activities"][0]["name"] == "chess"


@pytest.mark.parametrize(
    "wrong",
    [
        [intents.Intents.GUILDS, intents.Intents.GUILD_MEMBERS],
        "GUILDS",
        None,
        intents.Intents,
    ],
)
def test_intents_in_a_list_say_how_to_join_them(wrong) -> None:
    for connect in (
        gateway.GatewayClient,
        lambda *token, **more: sharding.ShardedGateway(
            *token, count=1, **more
        ),
    ):
        with pytest.raises(ValueError, match=r"Join several with \|") as error:
            connect("fake-token", intents=wrong)
        assert "fake-token" not in str(error.value)
