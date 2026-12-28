"""After a form, a test refuses the same things as Discord."""

import pytest

from phobos import commands
from phobos import components
from phobos import errors
from phobos import interactions
from phobos import testing

Context = interactions.Context


@components.form("more", "More", fields={"a": components.TextField("A")})
async def more(context: Context, a: str) -> None:
    await context.respond(a)


@components.button("again", "Again")
async def again(context: Context) -> None:
    await context.open_form(more.build())


async def test_no_form_can_open_from_a_form() -> None:
    @components.form("ask", "Ask", fields={"a": components.TextField("A")})
    async def ask(context: Context, a: str) -> None:
        if a == "first":
            await context.respond("Wait")
        await context.open_form(more.build())

    for text in ("first", "at once"):
        ada = testing.FakeContext()
        with pytest.raises(
            errors.ComponentError, match="open a form from another form"
        ):
            await testing.submit(ask, ada, a=text)
        assert ada.form is None


async def test_after_a_form_a_button_or_command_can_open_one() -> None:
    @commands.command()
    async def start(context: Context) -> None:
        """Start."""
        await context.open_form(more.build())

    ada = testing.FakeContext()
    for use, opener in ((testing.click, again), (testing.run, start)):
        (answer,) = await testing.submit(more, ada, a="Hello")
        assert answer.content == "Hello"

        assert await use(opener, ada) == []
        assert ada.form == more.build()


async def update(context: Context) -> None:
    await context.update("Done")


async def delete(context: Context) -> None:
    await context.delete()


@pytest.mark.parametrize("then", [update, delete])
@pytest.mark.parametrize("is_late", [False, True])
async def test_after_a_form_there_is_no_answer_to_change(
    then, is_late
) -> None:
    """Discord says "not found", also after one more message."""

    async def work(context: Context) -> None:
        await context.open_form(more.build())
        if is_late:
            await context.respond("Fill it, please")
        with pytest.raises(errors.NotFoundError, match="Unknown Message"):
            await then(context)

    @components.button("ask", "Ask")
    async def button(context: Context) -> None:
        await work(context)

    @commands.command()
    async def ask(context: Context) -> None:
        """Ask."""
        await work(context)

    said = ["Fill it, please"] if is_late else []
    for answers in (
        await testing.click(button),
        await testing.run(ask),
    ):
        assert [answer.content for answer in answers] == said


async def test_an_answer_after_a_form_can_change_itself() -> None:
    @commands.command()
    async def ask(context: Context) -> None:
        """Ask."""
        await context.open_form(more.build())
        answer = await context.respond("Fill it")
        await answer.edit("Fill it, please")

    (answer,) = await testing.run(ask)

    assert answer.content == "Fill it, please"
