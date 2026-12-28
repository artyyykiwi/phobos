"""Uses buttons, menus and forms as a person would."""

from collections.abc import Iterable, Mapping, Sequence
import functools
import itertools
from typing import Any, Final, Unpack, override

import msgspec

from phobos import components
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos.testing import calls
from phobos.testing import contexts
from phobos.testing import running

type Owner = models.User | models.Member | int | msgspec.UnsetType
"""The only person who may use something. Left out, everybody may."""

type Pick = str | models.User | models.Member | models.Role | models.Channel
"""What somebody can pick from a menu."""

_BOT: Final = models.User(id=models.Snowflake(1), username="phobos", bot=True)
_OBJECTS: Final[Mapping[type[models.SelectMenu], tuple[type, ...]]] = {
    models.UserSelect: (models.User, models.Member),
    models.RoleSelect: (models.Role,),
    models.MentionableSelect: (models.User, models.Member, models.Role),
    models.ChannelSelect: (models.Channel,),
}
"""What people can pick from the menus that Discord fills."""

_ids: Final = itertools.count(2_000_001)


async def click[S: models.Model](
    button: components.Button[S],
    context: contexts.FakeContext | None = None,
    state: S | None = None,
    /,
    *,
    only_for: Owner = msgspec.UNSET,
) -> list[contexts.Answer]:
    """Clicks a button, with its `needs`, checks and hooks.

    Those of its plugin and of the bot do not run, because the button
    does not know them.

    Example:
        answers = await testing.click(pay, None, Order(coins=5))
        assert answers[0].content == "You have paid 5 coins."

    Args:
        button: The button as an object.
        context: Who clicks. Without one, somebody who may do nothing
            special, in a server. The button is below its `message`, or
            below an empty one.
        state: What `build` got.
        only_for: The same. If this is not the person of the context,
            they read "This is not for you.".

    Returns:
        Every answer, the oldest first. A refusal is an answer too. If
        the code has changed the message with the button, this message
        is there too.

    Raises:
        errors.ComponentError: This is no button, or something in it is
            wrong.
        errors.NotSharedError: `shared` of the context misses a value.
        Exception: What the code raised and nobody has handled.
    """
    if not _is_a(button, components.Button):
        raise _explain("click", "button", "Yes()")
    use = _Use(button, context)
    build: Any = button.build
    return await use.click(
        build(state, only_for=only_for),
        models.InteractionData(component_type=models.ComponentType.BUTTON),
    )


async def pick[S: models.Model](
    menu: components.Menu[S],
    context: contexts.FakeContext | None = None,
    state: S | None = None,
    /,
    *,
    picked: Sequence[Pick],
    choices: components.MenuChoices | None = None,
    only_for: Owner = msgspec.UNSET,
) -> list[contexts.Answer]:
    """Picks something from a menu. All else is as with `click`.

    Example:
        answers = await testing.pick(pick_color, picked=["r"])

    Args:
        menu: The menu as an object.
        context: See `click`.
        state: See `click`.
        picked: What the person picks. For a menu with choices, this is
            what the bot gets, such as `"r"`. For any other, these are
            the objects, such as a `models.User`.
        choices: What `build` got, if the menu itself has no choices.
        only_for: See `click`.

    Returns:
        See `click`.

    Raises:
        errors.BadValueError: Nobody can pick this in Discord.
        errors.ComponentError: This is no menu, or something in it is
            wrong.
        errors.NotSharedError: `shared` of the context misses a value.
        Exception: What the code raised and nobody has handled.
    """
    if not _is_a(menu, components.Menu):
        raise _explain("pick", "menu", "Color()")
    use = _Use(menu, context)
    build: Any = menu.build
    part: models.SelectMenu = build(state, choices=choices, only_for=only_for)
    _check_picked(menu.name, part, picked)
    values, resolved = _split(picked)
    return await use.click(
        part,
        models.InteractionData(
            component_type=models.ComponentType(menu.kind),
            values=values,
            resolved=resolved,
        ),
    )


async def submit[S: models.Model](
    form: components.Form[S],
    context: contexts.FakeContext | None = None,
    state: S | None = None,
    /,
    **filled: object,
) -> list[contexts.Answer]:
    """Sends a form. All else is as with `click`.

    Example:
        answers = await testing.submit(report, text="It is broken")

    Args:
        form: The form as an object.
        context: See `click`. With a `message`, it is the one with the
            button that opened the form.
        state: See `click`.
        **filled: What the person enters, by the name of the field. This
            is what the code gets, such as a text, True, or a list of
            `models.Attachment`. What is missing stays as it was when
            the form opened.

    Returns:
        See `click`. If a field does not take what is there, the answer
        says so.

    Raises:
        errors.BadValueError: The form has no field with such a name.
        errors.ComponentError: This is no form, or something in it is
            wrong.
        errors.NotSharedError: `shared` of the context misses a value.
        Exception: What the code raised and nobody has handled.
    """
    if not _is_a(form, components.Form):
        raise _explain("submit", "form", "Note()")
    for name in filled:
        if name not in form.fields:
            raise errors.BadValueError(
                f"The form {form.name!r} has no field {name!r}."
                f"{errors.did_you_mean(name, form.fields)}"
            )
    use = _Use(form, context)
    build: Any = form.build
    values: list[object] = []
    parts: list[models.FormPart] = []
    for name, field in form.fields.items():
        part = field.draw(name)
        value = filled.get(name, _find_start(part))
        if hasattr(part, "max_values"):  # Discord sends a list for these.
            several = value if calls.is_list(value) else [value]
            values += several
            parts.append(
                models.FormPart(custom_id=name, values=_split(several)[0])
            )
        else:
            parts.append(models.FormPart(custom_id=name, value=value))
    return await use.send(
        models.InteractionType.MODAL_SUBMIT,
        models.InteractionData(
            custom_id=build(state).custom_id,
            components=tuple(parts),
            resolved=_split(values)[1],
        ),
    )


class _Registry(components.ComponentRegistry):
    """Runs a component, but answers into a fake context."""

    def __init__(
        self,
        context: contexts.FakeContext,
        rest: interactions.AnswerCalls,
        **settings: Unpack[hooks.RegistrySettings],
    ) -> None:
        """Remembers who clicks."""
        super().__init__(rest, **settings)
        self._context = context

    @override
    def build_context(
        self, event: events.InteractionCreate
    ) -> interactions.Context:
        return self._context


class _Use:
    """One use of a component."""

    def __init__(
        self,
        component: components.Component,
        context: contexts.FakeContext | None,
    ) -> None:
        """Adds the component to a bot, which looks for mistakes."""
        self._context = context or contexts.FakeContext()
        self._context.start_again()
        self._stage = running.Stage(
            self._context,
            functools.partial(_Registry, self._context),
            [component],
        )

    async def click(
        self,
        part: models.Button | models.SelectMenu,
        data: models.InteractionData,
    ) -> list[contexts.Answer]:
        """Puts a button or a menu below a message, and uses it."""
        message = self._context.find_message() or models.Message(
            id=models.Snowflake(next(_ids)),
            channel_id=self._context.channel_id or models.Snowflake(3),
            author=_BOT,
        )
        if not _has(message, part.custom_id):
            message = models.replace(
                message, components=(*message.components, layouts.row(part))
            )
        message = self._context.rest.connect(message)
        with self._context.lend(message):
            return await self.send(
                models.InteractionType.MESSAGE_COMPONENT,
                msgspec.structs.replace(data, custom_id=part.custom_id),
                message,
            )

    async def send(
        self,
        kind: models.InteractionType,
        data: models.InteractionData,
        message: models.Message | None = None,
    ) -> list[contexts.Answer]:
        """Gives the event to the bot, and returns the answers."""
        event = events.InteractionCreate(
            id=models.Snowflake(next(_ids)),
            application_id=_BOT.id,
            type=kind,
            token=models.Secret("test"),
            data=data,
            user=self._context.user,
            message=message,
        )
        is_form = kind is models.InteractionType.MODAL_SUBMIT
        self._context.is_in_form = is_form
        await self._stage.registry.handle(self._context.rest.connect(event))
        return self._stage.finish()


def _split(
    given: Iterable[object],
) -> tuple[tuple[str, ...], models.Resolved]:
    """Returns what Discord sends: the values, and what they mean."""
    values: list[str] = []
    found: dict[str, dict[models.Snowflake, Any]] = {}
    for each in given:
        one = each
        if isinstance(one, models.Member) and one.user is not None:
            found.setdefault("members", {})[one.user.id] = one
            one = one.user
        for kind, place in (
            (models.User, "users"),
            (models.Role, "roles"),
            (models.Channel, "channels"),
            (models.Attachment, "attachments"),
        ):
            if isinstance(one, kind):
                found.setdefault(place, {})[one.id] = one
                values.append(str(one.id))
        if isinstance(one, str):
            values.append(one)
    return tuple(values), models.Resolved(**found)


def _check_picked(
    name: str, menu: models.SelectMenu, picked: Sequence[object]
) -> None:
    """Refuses what the app of a person would not let them pick.

    Raises:
        errors.BadValueError: The test is wrong, and not the bot.
    """
    if not menu.min_values <= len(picked) <= menu.max_values:
        raise errors.BadValueError(
            f"In Discord, somebody picks {menu.min_values} to "
            f"{menu.max_values} in the menu {name!r}, not {len(picked)}."
        )
    if isinstance(menu, models.StringSelect):
        offers = [option.value for option in menu.options]
        is_there = all(one in offers for one in picked)
        advice = (
            f"Use what the bot gets, such as {offers[0]!r}, and not what "
            "people read."
        )
    else:
        kinds = _OBJECTS[type(menu)]
        is_there = all(isinstance(one, kinds) for one in picked)
        advice = (
            "Discord fills it, so give the objects, such as "
            f"models.{kinds[0].__name__}(id=...)."
        )
    if not is_there:
        raise errors.BadValueError(
            f"In Discord, the menu {name!r} does not offer this. {advice}"
        )


def _has(message: models.Message, custom_id: str | None) -> bool:
    """Whether a message shows a button or a menu already."""
    return any(
        getattr(part, "custom_id", None) == custom_id
        for row in message.components
        if isinstance(row, models.ActionRow)
        for part in row.components
    )


def _find_start(part: models.Component) -> object:
    """Returns what is in a field when the form opens."""
    if isinstance(part, models.Checkbox):
        return part.default
    if isinstance(part, models.StringSelect):
        return [option.value for option in part.options if option.default]
    return [] if hasattr(part, "max_values") else None


def _is_a(value: object, kind: type) -> bool:
    """Whether this is right. Type checkers can miss a mistake."""
    return isinstance(value, kind)


def _explain(name: str, kind: str, example: str) -> errors.ComponentError:
    """Says what one of the functions here takes."""
    return errors.ComponentError(
        f"testing.{name} takes a {kind} as an object, such as {example}, or "
        f"what stands below @components.{kind}."
    )
