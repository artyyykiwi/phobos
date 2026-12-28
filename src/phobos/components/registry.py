"""Knows all buttons, menus and forms of a bot, and runs them."""

from collections.abc import Callable, Sequence
import logging
from typing import Final, Unpack, override

from phobos import errors
from phobos import events
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import models
from phobos.components import base
from phobos.components import carrying
from phobos.components import states

_log = logging.getLogger(__name__)

_MINE: Final = (
    models.InteractionType.MESSAGE_COMPONENT,
    models.InteractionType.MODAL_SUBMIT,
)


class _Placed(hooks_lib.Surroundings, frozen=True, kw_only=True, eq=False):
    """A component, with what its plugin puts around it."""

    component: base.Component


class ComponentRegistry(hooks_lib.Registry):
    """All buttons, menus, pages and forms of a bot.

    Give it every event with `handle`. It leaves alone what it does not
    know, because other code can wait for it.
    """

    def __init__(
        self,
        rest: interactions.AnswerCalls,
        **settings: Unpack[hooks_lib.RegistrySettings],
    ) -> None:
        """Starts empty.

        Args:
            rest: What sends the answers, such as a `RESTClient`.
            **settings: See `hooks.RegistrySettings`.

        Raises:
            errors.CommandError: A check or a hook could not work.
        """
        super().__init__(rest, **settings)
        self._places: dict[str, _Placed] = {}

    def add(
        self,
        component: base.Component,
        *,
        checks: Sequence[hooks_lib.Check] = (),
        hooks: Sequence[hooks_lib.Hook] = (),
        is_enabled: Callable[[int], bool] | None = None,
        tracker: hooks_lib.Tracker | None = None,
    ) -> Callable[[], None]:
        """Adds a button, a menu, pages or a form.

        Args:
            component: An object, not a class.
            checks: They run before its own checks. A plugin has some.
            hooks: They run around its own hooks. A plugin has some.
            is_enabled: Says if it works in the server with this ID.
                Without it, it works everywhere.
            tracker: Gets to know about each use. A plugin has one.

        Returns:
            A function that removes it again. If someone uses it at that
            moment, this goes on. A second call does nothing.

        Raises:
            errors.ComponentError: Something in it is wrong, or its name
                is taken. A button and a form cannot share one either.
            errors.CommandError: A check or a hook could not work.
        """
        if not _is_component(component):
            raise errors.ComponentError(
                f"{component!r} is no component. Add an object, such as "
                "Explain(), or make a button of a function with "
                "components.button."
            )
        component.validate()
        if tracker is not None:
            hooks = (tracker.track, *hooks)
        hooks_lib.check_surroundings(
            component.describe(), checks, hooks, is_enabled=is_enabled
        )
        name = component.name
        if (other := self._places.get(name)) is not None:
            raise errors.ComponentError(
                f"{component.describe()}: the name {name!r} is taken by "
                f"{other.component.describe()}. Rename the newer one, because "
                "its buttons on old messages stop working after that."
            )
        placed = _Placed(
            component=component,
            checks=(
                *component.list_guards(),
                *self._checks,
                *checks,
                *component.checks,
            ),
            hooks=(*self._hooks, *hooks, *component.hooks),
            is_enabled=is_enabled,
            tracker=tracker,
        )
        self._places[name] = placed

        def remove() -> None:
            if self._places.get(name) is placed:
                del self._places[name]

        return remove

    def build_context(
        self, event: events.InteractionCreate
    ) -> interactions.Context:
        """Returns what the component gets. Override it for your own."""
        return interactions.InteractionContext(event, self._rest)

    async def handle(self, event: events.InteractionCreate) -> None:
        """Runs what someone clicked, picked or sent.

        It ignores commands, and everything with another name. No error
        of a component gets out.

        Raises:
            errors.DecodeError: The event names no person. Discord never
                sends such a click.
        """
        if event.type not in _MINE:
            return
        custom_id = event.data.custom_id
        whole = states.split(custom_id)
        name = None if whole is None else whole.name
        placed = None if name is None else self._places.get(name)
        if placed is None:
            _note_unknown(name)
            return
        context = self.build_context(event)
        use = placed.component.prepare(self.shared)

        async def work() -> None:
            if not use.fits(event):
                raise base.refuse(use, "It was something else before.")
            await use.receive(context, event)

        async def enter() -> None:
            # Before everything else, so that a stranger cannot use up
            # the cooldown of the button, and no hook runs for nothing.
            carrying.check_owner(use, custom_id, context.user)
            await placed.surround(context, work)

        await self._supervise(
            use,
            hooks_lib.Surroundings(tracker=placed.tracker),
            context,
            enter,
            name=f"The {use.type_name} {name!r}",
        )

    @override
    def list_missing(self) -> list[str]:
        """Returns one sentence for each shared value that is missing.

        Look at this before the bot connects.
        """
        sentences = [
            sentence
            for name, placed in self._places.items()
            for sentence in placed.component.list_missing(
                f"The {placed.component.type_name} {name!r}", self.shared
            )
        ]
        return sentences + super().list_missing()


def _note_unknown(name: str | None) -> None:
    """Leaves a trace, because the person sees that nothing works.

    Args:
        name: Its name, or `None` if Phobos did not make it.
    """
    if name is None:
        # Its data can be private, so it stays out of the log.
        _log.info("Someone used a button or a form that is not from Phobos.")
        return
    _log.warning(
        "Someone used the button or the form %r, but this registry does not "
        "have it. If no other one has it, did you forget to add it, was it "
        "renamed, or is its plugin not loaded?",
        name,
    )


def _is_component(value: object) -> bool:
    """Whether this is a component. Type checkers can miss a mistake."""
    return isinstance(value, base.Component)
