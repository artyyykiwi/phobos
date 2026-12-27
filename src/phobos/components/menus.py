"""Menus, where people pick from a list."""

import abc
from collections.abc import Iterable, Iterator, Mapping, Sequence
import enum
from typing import Final, override

import msgspec

from phobos import errors
from phobos import events
from phobos import interactions
from phobos import models
from phobos import options as options_lib
from phobos.components import base


class MenuKind(enum.IntEnum):
    """What people pick. The numbers are Discord's."""

    TEXT = 3
    """One of your own `choices`."""

    USER = 5
    ROLE = 6
    MENTIONABLE = 7
    """People and roles."""

    CHANNEL = 8


_FILLED: Final[Mapping[MenuKind, type[models.SelectMenu]]] = {
    MenuKind.USER: models.UserSelect,
    MenuKind.ROLE: models.RoleSelect,
    MenuKind.MENTIONABLE: models.MentionableSelect,
    MenuKind.CHANNEL: models.ChannelSelect,
}
"""The menus that Discord fills."""

_MOST_CHOICES: Final = 25
"""How many a menu can offer, and how many people can pick."""


class Menu[S: models.Model](base.StatefulComponent[S]):
    """A menu. `build` makes one for a message."""

    type_name = "menu"

    kind: MenuKind = MenuKind.TEXT
    """What people pick. Discord fills every other kind by itself."""

    choices: options_lib.Choices[str] = ()
    """Up to 25, such as `{"Red": "r"}`. `pick` gets the `"r"`.

    Leave it out if they are different each time, and give them to
    `build`.
    """

    placeholder: str = ""
    """What people read before they pick."""

    min_values: int = 1
    max_values: int = 1
    """How many they can pick, up to 25."""

    users: Sequence[models.User] = ()
    """In `pick`, the people that someone picked."""

    roles: Sequence[models.Role] = ()
    """In `pick`, the roles that someone picked."""

    channels: Sequence[models.Channel] = ()
    """In `pick`, the channels that someone picked."""

    @abc.abstractmethod
    async def pick(
        self, context: interactions.Context, state: S, values: Sequence[str]
    ) -> None:
        """Does the work. `context.update` changes the message.

        Args:
            context: Who picked, and how to answer.
            state: What `build` got.
            values: What the person picked. Phobos has checked that the
                menu offered it. For people, roles and channels, these
                are the IDs, and `self.users` and so on have the rest.
        """

    @classmethod
    def build(
        cls, state: S, *, choices: options_lib.Choices[str] | None = None
    ) -> models.SelectMenu:
        """Makes a menu for a message. It needs a `layouts.row` alone.

        Args:
            state: What `pick` gets.
            choices: What to pick from, if the class does not say it.

        Raises:
            errors.PayloadTooLargeError: The state is too large.
            errors.ComponentError: A value cannot travel in it, it is
                not clear what people can pick, or there are fewer
                choices than `min_values`.
        """
        if choices is not None and cls.choices:
            raise errors.ComponentError(
                f"The menu {cls.name!r} has its choices already. Remove "
                "them here, or in the class."
            )
        custom_id = base.pack(cls, state, cls.state_type)
        return cls._draw(custom_id, choices or cls.choices)

    @classmethod
    def _draw(
        cls, custom_id: str, choices: options_lib.Choices[str]
    ) -> models.SelectMenu:
        try:
            menu = _begin(
                cls.kind, choices, least=cls.min_values, most=cls.max_values
            )
        except ValueError as error:
            raise errors.ComponentError(
                f"The menu {cls.name!r} cannot work. {error}"
            ) from None
        return msgspec.structs.replace(
            menu,
            custom_id=custom_id,
            placeholder=cls.placeholder or None,
            min_values=cls.min_values,
            required=cls.min_values > 0,
        )

    @override
    def fits(self, event: events.InteractionCreate) -> bool:
        return event.data.component_type == models.ComponentType(self.kind)

    @override
    async def receive(
        self, context: interactions.Context, event: events.InteractionCreate
    ) -> None:
        state = base.unpack(self, event.data.custom_id, self.state_type)
        values = event.data.values
        if (
            not self.min_values <= len(values) <= self.max_values
            or len(set(values)) < len(values)
            or not set(values) <= self._list_offers(event)
        ):
            raise base.refuse(self, "It does not offer this.")
        found = event.data.resolved
        self.users = find_picked(values, found.users)
        self.roles = find_picked(values, found.roles)
        self.channels = find_picked(values, found.channels)
        await self.pick(context, state, values)

    def _list_offers(self, event: events.InteractionCreate) -> set[str]:
        """Returns every value that the code can get."""
        if self.kind in _FILLED:
            found = event.data.resolved
            return {
                str(key)
                for objects in (found.users, found.roles, found.channels)
                for key in objects
            }
        options = list_options(self.choices) or _find_options(event)
        return {option.value for option in options}

    @override
    def validate(self) -> None:
        super().validate()
        base.check_methods(self, "pick", called_by="receive")
        if self.kind not in tuple(MenuKind):
            raise base.mistake(
                self,
                f"{self.kind!r} cannot be its kind. Use a "
                "components.MenuKind, such as MenuKind.USER.",
            )
        choices = self.choices
        if self.kind not in _FILLED and not choices:
            # `build` gets the real ones. With fewer than `min_values`,
            # a good menu would look wrong here.
            count = max(1, min(self.max_values, _MOST_CHOICES))
            choices = [f"sample {number}" for number in range(count)]
        base.check_look(self, self._draw(self.name, choices))


def _begin(
    kind: MenuKind,
    choices: options_lib.Choices[str],
    *,
    least: int,
    most: int,
) -> models.SelectMenu:
    """Makes a menu that only knows what people can pick.

    Raises:
        ValueError: The choices are missing, wrong, too many or too few.
    """
    options = list_options(choices)
    if kind in _FILLED:
        if options:
            raise ValueError(
                "Discord fills this kind of menu, so remove its choices."
            )
        return _FILLED[kind](max_values=most)
    if not options:
        raise ValueError(
            "It has no choices. Write them into the class, or give them to "
            "build."
        )
    # If `least` itself is wrong, more choices would not help. The check
    # of the whole menu finds that.
    if len(options) < least <= min(most, _MOST_CHOICES):
        raise ValueError(
            f"People must pick at least {least}, but it offers only "
            f"{len(options)}. Give it more choices, or lower min_values."
        )
    # With choices from a database, there can be fewer.
    return models.StringSelect(
        options=options, max_values=min(most, len(options))
    )


def list_options(
    choices: options_lib.Choices[str],
) -> tuple[models.SelectOption, ...]:
    """Turns `{"Red": "r"}` or `["red"]` into the lines of a menu.

    Raises:
        ValueError: These are no choices.
    """
    found = options_lib.choices_from(choices) if _is_list(choices) else None
    # Type checkers find this too, but not everybody has one.
    if found is None or not all(
        _is_text(choice.name) and _is_text(choice.value) for choice in found
    ):
        raise ValueError(
            'choices must be a list of texts, or a dict such as {"Red": "r"}.'
        )
    return tuple(
        models.SelectOption(label=choice.name, value=choice.value)
        for choice in found
    )


def find_picked[T](
    values: Iterable[str], found: Mapping[models.Snowflake, T]
) -> tuple[T, ...]:
    """Returns what belongs to some IDs, in the order of the person.

    Args:
        values: The IDs. What is not there stays out of the result.
        found: The objects behind them. Discord promises no order.
    """
    known = {str(key): each for key, each in found.items()}
    return tuple(known[value] for value in values if value in known)


def _is_list(value: object) -> bool:
    """Whether this is a list or a `dict`. A text alone is neither."""
    return isinstance(value, Sequence | Mapping) and not isinstance(value, str)


def _is_text(value: object) -> bool:
    return isinstance(value, str)


def _find_options(
    event: events.InteractionCreate,
) -> tuple[models.SelectOption, ...]:
    """Returns what the menu in the message offers.

    The message comes from Discord, so nobody could change it.
    """
    if event.message is not None:
        for part in _flatten(event.message.components):
            if (
                isinstance(part, models.StringSelect)
                and part.custom_id == event.data.custom_id
            ):
                return part.options
    return ()


def _flatten(parts: Iterable[models.Component]) -> Iterator[models.Component]:
    """Returns every part that a menu can be or stand in."""
    for part in parts:
        yield part
        if isinstance(part, models.ActionRow | models.Container):
            yield from _flatten(part.components)
        elif isinstance(part, models.Collapsible):
            for item in part.items:
                yield from _flatten(item.components)
