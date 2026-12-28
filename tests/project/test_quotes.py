"""The errors that the pages quote are the ones that people get.

People copy an error into a search. If the page has the text of an older
version, they find nothing. Each function here makes one mistake.
"""

import inspect

import pytest

from phobos import bot
from phobos import cache
from phobos import events
from phobos import layouts
from phobos import models
from phobos import restful
from phobos import shared
from phobos import testing
from project import pages

PAGES = {page.name: page.text.replace("`", "") for page in pages.read_all()}
CHANNEL = models.Channel(
    id=models.Snowflake(5), type=models.ChannelType.GUILD_TEXT
)


async def write_an_id_as_text() -> None:
    async with restful.RESTClient("token") as rest:
        await rest.send_message("5", "Hi")


async def write_an_object_as_an_id() -> None:
    async with restful.RESTClient("token") as rest:
        await rest.send_message(CHANNEL, "Hi")


async def forget_the_cache() -> None:
    app = bot.Bot("token")

    @app.listen
    async def note_deleted(
        event: events.MessageDelete, memory: shared.Shared[cache.Cache]
    ) -> None: ...

    await app.check()


async def ask_a_cache_that_hears_nothing() -> None:
    cache.Cache(messages=10).before(
        events.MessageDelete(
            id=models.Snowflake(1), channel_id=models.Snowflake(5)
        )
    )


async def send_a_layout_with_embeds() -> None:
    card = layouts.Embed("Hi")
    await testing.FakeContext().respond(layouts.layout("Hi"), embeds=[card])


async def send_a_box_beside_a_text() -> None:
    parts = [layouts.box("Hi")]
    await testing.FakeContext().respond("Hi", components=parts)


NO_ID = "An ID must be a number, but this is"


@pytest.mark.parametrize(
    ("page", "make", "quote"),
    [
        (
            "guides/rest.md",
            write_an_id_as_text,
            f"ValueError: {NO_ID} a text. Write int(...).",
        ),
        (
            "how-it-works/ids-and-permissions.md",
            write_an_id_as_text,
            f"ValueError: {NO_ID} a text. Write int(...).",
        ),
        (
            "coming-from-hikari.md",
            write_an_object_as_an_id,
            f"ValueError: {NO_ID} Channel. Write channel.id.",
        ),
        (
            "guides/moderation.md",
            forget_the_cache,
            "note_deleted wants 'memory', but the bot has no cache. "
            "Write bot.Bot(cache=cache.Cache(...)).",
        ),
        (
            "guides/cache.md",
            ask_a_cache_that_hears_nothing,
            "NotCachedError: This cache hears no events, so it knows nothing.",
        ),
        (
            "guides/layouts.md",
            send_a_layout_with_embeds,
            "a layout cannot hold embeds too, so use layouts.text, "
            "layouts.box and layouts.row for them",
        ),
        (
            "guides/layouts.md",
            send_a_box_beside_a_text,
            "layouts.box cannot stand in components, only in layouts.layout",
        ),
    ],
)
async def test_the_page_quotes_the_error_that_comes(page, make, quote) -> None:
    with pytest.raises(Exception) as caught:
        await make()

    said = f"{type(caught.value).__name__}: {caught.value}"
    assert quote in said.replace("`", "")
    assert quote in PAGES[page]


def test_the_page_names_the_call_that_nobody_awaits() -> None:
    call = restful.RESTClient("token").send_message(2, "Hi")
    assert inspect.iscoroutine(call)
    call.close()

    line = f"RuntimeWarning: coroutine '{call.__qualname__}' was never awaited"
    assert line in PAGES["guides/rest.md"]
