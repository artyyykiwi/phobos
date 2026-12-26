"""Pages that people turn with two buttons."""

import abc
import copy
from typing import override

import msgspec

from phobos import errors
from phobos import events
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos.components import base


class _Place(models.Model, frozen=True, kw_only=True):
    """What the two buttons carry.

    The names of the fields travel too. If you change one, the pages on
    old messages do not turn any more.
    """

    number: int
    """The page to show after the click. The first one is 0."""

    opener_id: models.Snowflake


class Pages(base.Component):
    """Pages with the buttons "Back" and "Next".

    Nothing is kept in memory, so they turn after a restart too. Add an
    object to the registry, and open one with `Help().open(context)`.

    Its `checks` and `hooks` run for every page, also for the first one.
    """

    type_name = "button"

    for_everyone: bool = False
    """Whether others can turn them too, not only who opened them."""

    back_label: str = "Back"
    next_label: str = "Next"

    opener_id: models.Snowflake
    """Who opened the pages. `count` and `show` can use it."""

    @abc.abstractmethod
    async def count(self) -> int:
        """Returns how many pages there are now."""

    @abc.abstractmethod
    async def show(self, number: int) -> str | layouts.Message:
        """Returns one page.

        If one page is a layout, all of them must be one. Discord cannot
        turn a layout back into a classic message.

        Args:
            number: Which one. The first is 0.
        """

    async def open(self, context: interactions.Context) -> None:
        """Answers with the first page.

        What a plugin or a bot puts around the pages does not run here,
        because it ran already for the command that calls this.

        Raises:
            errors.CheckFailedError: A check of the pages refuses the
                person, or there are no pages. The person reads that.
        """
        use = copy.copy(self)
        use.opener_id = context.user.id

        async def work() -> None:
            await context.respond(
                await use._draw(0), private=True if self.ephemeral else None
            )

        around = hooks_lib.Surroundings(checks=self.checks, hooks=self.hooks)
        await around.surround(context, work)

    @override
    def fits(self, event: events.InteractionCreate) -> bool:
        return event.data.component_type is models.ComponentType.BUTTON

    @override
    async def receive(
        self, context: interactions.Context, event: events.InteractionCreate
    ) -> None:
        place = base.unpack(self, event.data.custom_id, _Place)
        if not self.for_everyone and context.user.id != place.opener_id:
            raise errors.CheckFailedError(
                "Only the person who opened this can turn the pages."
            )
        self.opener_id = place.opener_id
        await context.update(await self._draw(place.number))

    @override
    def validate(self) -> None:
        super().validate()
        base.check_methods(self, "count", "show", called_by="receive")
        base.check_look(self, *self._draw_buttons(0, 1, models.Snowflake(0)))

    async def _draw(self, number: int) -> layouts.Message:
        """Returns a page with its buttons.

        Args:
            number: The page. If it is gone, this takes the closest one.
        """
        count = await self.count()
        if count < 1:
            raise errors.CheckFailedError("There is nothing to show.")
        number = min(max(number, 0), count - 1)
        page = await self.show(number)
        row = layouts.row(*self._draw_buttons(number, count, self.opener_id))
        if isinstance(page, str):
            return layouts.Message(content=page, components=[row])
        if page.layout:
            return msgspec.structs.replace(page, layout=(*page.layout, row))
        return msgspec.structs.replace(
            page, components=(*page.components, row)
        )

    def _draw_buttons(
        self, number: int, count: int, opener_id: models.Snowflake
    ) -> tuple[models.Button, models.Button]:
        """Returns "Back" and "Next". They are grey at the ends."""

        def draw(label: str, target: int) -> models.Button:
            place = _Place(number=target, opener_id=opener_id)
            return models.Button(
                label=label,
                style=models.ButtonStyle.SECONDARY,
                custom_id=base.pack(type(self), place, _Place),
                disabled=not 0 <= target < count,
            )

        return (
            draw(self.back_label, number - 1),
            draw(self.next_label, number + 1),
        )
