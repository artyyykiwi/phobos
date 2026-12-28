"""Pages that people turn with two buttons."""

import abc
from collections.abc import Callable
import copy
from typing import Final, override

import msgspec

from phobos import errors
from phobos import events
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos.components import base
from phobos.components import carrying


class _Place(models.Model, frozen=True, kw_only=True):
    """What the two buttons of `Pages` carry.

    The names of the fields travel too. If you change one, the pages on
    old messages do not turn any more.
    """

    number: int
    """The page to show after the click. The first one is 0."""

    opener_id: models.Snowflake


class _StatefulPlace(_Place, frozen=True, kw_only=True):
    """What the two buttons of `StatefulPages` carry. The same holds."""

    state: bytes
    """What the pages are about, as `states.write` returns it."""


_LARGE_NUMBER: Final = 65_535
"""The largest number of a page that takes three bytes."""


class _Book(base.Component):
    """What both kinds of pages have in common."""

    type_name = "button"

    for_everyone: bool = False
    """Whether others can turn them too, not only who opened them."""

    back_label: str = "Back"
    next_label: str = "Next"

    opener_id: models.Snowflake
    """Who opened the pages. `count` and `show` can use it."""

    @abc.abstractmethod
    async def _ask_count(self) -> int:
        """Returns how many pages there are now."""

    @abc.abstractmethod
    async def _ask_page(
        self, number: int
    ) -> str | layouts.Embed | layouts.Message:
        """Returns one page."""

    @abc.abstractmethod
    def _pack_place(self, number: int) -> str:
        """Returns the `custom_id` of a button that leads to a page."""

    async def _open_first(self, context: interactions.Context) -> None:
        """Answers with the first page. Call this only on a copy."""
        self.opener_id = context.user.id
        # The numbers become longer. Without this, a state could fit on
        # the first pages, and fail on a later one.
        self._pack_place(_LARGE_NUMBER)

        async def work() -> None:
            await context.respond(
                await self._draw(0), private=True if self.ephemeral else None
            )

        around = hooks_lib.Surroundings(
            checks=(*self.list_guards(), *self.checks), hooks=self.hooks
        )
        await around.surround(context, work)

    async def _turn_to(
        self, context: interactions.Context, to: _Place
    ) -> None:
        """Changes the message to another page.

        Raises:
            errors.CheckFailedError: Somebody else opened the pages.
        """
        if not self.for_everyone and context.user.id != to.opener_id:
            raise errors.CheckFailedError(
                "Only the person who opened this can turn the pages."
            )
        self.opener_id = to.opener_id
        await context.update(await self._draw(to.number))

    @override
    def fits(self, event: events.InteractionCreate) -> bool:
        return event.data.component_type is models.ComponentType.BUTTON

    @override
    def validate(self) -> None:
        super().validate()
        base.check_methods(self, "count", "show", called_by="receive")
        # Only the texts matter here, and nobody knows a state yet.
        base.check_look(self, *self._draw_buttons(0, 1, str))

    async def _draw(self, number: int) -> layouts.Message:
        """Returns a page with its buttons.

        Args:
            number: The page. If it is gone, this takes the closest one.
        """
        count = await self._ask_count()
        if count < 1:
            raise errors.CheckFailedError("There is nothing to show.")
        number = min(max(number, 0), count - 1)
        page = layouts.join(await self._ask_page(number))
        row = layouts.row(*self._draw_buttons(number, count, self._pack_place))
        if page.layout:
            return msgspec.structs.replace(page, layout=(*page.layout, row))
        return msgspec.structs.replace(
            page, components=(*page.components, row)
        )

    def _draw_buttons(
        self, number: int, count: int, pack: Callable[[int], str]
    ) -> tuple[models.Button, models.Button]:
        """Returns "Back" and "Next". They are grey at the ends.

        Args:
            number: The page between them.
            count: How many pages there are.
            pack: Makes the `custom_id` for the number of a page.
        """

        def draw(label: str, target: int) -> models.Button:
            return models.Button(
                label=label,
                style=models.ButtonStyle.SECONDARY,
                custom_id=pack(target),
                disabled=not 0 <= target < count,
            )

        return (
            draw(self.back_label, number - 1),
            draw(self.next_label, number + 1),
        )


class Pages(_Book):
    """Pages with the buttons "Back" and "Next".

    Nothing is kept in memory, so they turn after a restart too. Add an
    object to the registry, and open one with `Help().open(context)`.

    The buttons carry only the number of the page, and who opened it.
    What you give to `Help(...)` is gone after the first click. For
    pages about something, such as a search, use `StatefulPages`.

    Its `checks` and `hooks` run for every page, also for the first one.
    """

    @abc.abstractmethod
    async def count(self) -> int:
        """Returns how many pages there are now."""

    @abc.abstractmethod
    async def show(self, number: int) -> str | layouts.Embed | layouts.Message:
        """Returns one page.

        If one page is a layout, all of them must be one. Discord cannot
        turn a layout back into a classic message.

        Args:
            number: Which one. The first is 0.
        """

    async def open(self, context: interactions.Context) -> None:
        """Answers with the first page.

        Only this page comes from the object that you call it on. The
        others come from the object that you added. So values in `self`
        do not reach them.

        What a plugin or a bot puts around the pages does not run here,
        because it ran already for the command that calls this.

        Raises:
            errors.CheckFailedError: A check of the pages refuses the
                person, or there are no pages. The person reads that.
        """
        await copy.copy(self)._open_first(context)

    @override
    async def receive(
        self, context: interactions.Context, event: events.InteractionCreate
    ) -> None:
        place = carrying.unpack(self, event.data.custom_id, _Place)
        await self._turn_to(context, place)

    @override
    async def _ask_count(self) -> int:
        return await self.count()

    @override
    async def _ask_page(
        self, number: int
    ) -> str | layouts.Embed | layouts.Message:
        return await self.show(number)

    @override
    def _pack_place(self, number: int) -> str:
        place = _Place(number=number, opener_id=self.opener_id)
        return carrying.pack(type(self), place, _Place)


class StatefulPages[S: models.Model](_Book, base.StatefulComponent[S]):
    """Pages that know what they are about, such as a search.

        class Query(models.Model, frozen=True, kw_only=True):
            word: str


        class Search(components.StatefulPages[Query]):
            name = "search"
            state_type = Query

            async def count(self, state: Query) -> int: ...

            async def show(self, state: Query, number: int) -> str: ...


        await Search().open(context, Query(word="cat"))

    The state travels in the two buttons, together with the number of
    the page and who opened it. So there is less space for it than in a
    button of your own. Everything else works as in `Pages`.
    """

    _given: S

    @abc.abstractmethod
    async def count(self, state: S) -> int:
        """Returns how many pages there are now.

        Args:
            state: What `open` got.
        """

    @abc.abstractmethod
    async def show(
        self, state: S, number: int
    ) -> str | layouts.Embed | layouts.Message:
        """Returns one page. See `Pages.show`.

        Args:
            state: What `open` got.
            number: Which one. The first is 0.
        """

    async def open(self, context: interactions.Context, state: S) -> None:
        """Answers with the first page. See `Pages.open`.

        Args:
            context: Who wants to read it.
            state: What the pages are about. Every page gets it again.

        Raises:
            errors.PayloadTooLargeError: The state is too large.
            errors.ComponentError: A value cannot travel in it.
            errors.CheckFailedError: A check of the pages refuses the
                person, or there are no pages. The person reads that.
        """
        use = copy.copy(self)
        use._given = state
        await use._open_first(context)

    @override
    async def receive(
        self, context: interactions.Context, event: events.InteractionCreate
    ) -> None:
        place = carrying.unpack(self, event.data.custom_id, _StatefulPlace)
        self._given = carrying.read(self, place.state, self.state_type)
        await self._turn_to(context, place)

    @override
    async def _ask_count(self) -> int:
        return await self.count(self._given)

    @override
    async def _ask_page(
        self, number: int
    ) -> str | layouts.Embed | layouts.Message:
        return await self.show(self._given, number)

    @override
    def _pack_place(self, number: int) -> str:
        kind = self.state_type
        place = _StatefulPlace(
            number=number,
            opener_id=self.opener_id,
            state=carrying.write(type(self), self._given, kind),
        )
        what = f"{kind.__name__}, the number of the page and its opener"
        return carrying.pack(type(self), place, _StatefulPlace, what=what)
