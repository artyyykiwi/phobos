"""Menus, where people pick from a list, as classes or functions."""

import abc
from collections.abc import Callable, Coroutine, Mapping, Sequence
import enum
import typing
from typing import Any, Concatenate, Final, Unpack, overload, override

import msgspec

from phobos import callables
from phobos import errors
from phobos import events
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import models
from phobos import signatures
from phobos.components import base
from phobos.components import carrying
from phobos.components import choices as choices_lib
from phobos.components import states


class MenuKind(enum.IntEnum):
    """What people pick. The numbers are Discord's."""

    TEXT = 3
    """One of your own `choices`."""

    USER = 5
    ROLE = 6
    MENTIONABLE = 7
    """People and roles."""

    CHANNEL = 8


type _Pick[T] = Callable[
    Concatenate[interactions.Context, list[T], ...],
    Coroutine[Any, Any, object],
]
type _StatePick[S, T] = Callable[
    Concatenate[interactions.Context, S, list[T], ...],
    Coroutine[Any, Any, object],
]

type PickFunction = (
    _Pick[str]
    | _Pick[models.User]
    | _Pick[models.Role]
    | _Pick[models.Channel]
)
"""An `async def` that takes the context and what somebody picked.

Shared values can follow. The type of the list, such as `list[str]` or
`list[models.User]`, says what the menu offers. `Sequence[str]` is fine
too.
"""

type StatePickFunction[S] = (
    _StatePick[S, str]
    | _StatePick[S, models.User]
    | _StatePick[S, models.Role]
    | _StatePick[S, models.Channel]
)
"""The same with a state between the context and the list."""

_KINDS: Final[Mapping[object, MenuKind]] = {
    str: MenuKind.TEXT,
    models.User: MenuKind.USER,
    models.Role: MenuKind.ROLE,
    models.Channel: MenuKind.CHANNEL,
}
"""What the type in the list of a function stands for."""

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
    setting_advice = base.ADVICE_WITH_OWNER

    kind: MenuKind = MenuKind.TEXT
    """What people pick. Discord fills every other kind by itself."""

    choices: choices_lib.MenuChoices = ()
    """Up to 25, such as `{"Red": "r"}`. `pick` gets the `"r"`.

    For a description or an emoji, put `models.SelectOption` objects
    into a list. Leave `choices` out if they are different each time,
    and give them to `build`.
    """

    placeholder: str = ""
    """What people read before they pick."""

    min_values: int = 1
    max_values: int = 1
    """How many they can pick, up to 25."""

    channel_types: Sequence[models.ChannelType] = ()
    """Which channels to offer, for `MenuKind.CHANNEL`. Empty is all."""

    users: Sequence[models.User] = ()
    """In `pick`, the people that someone picked."""

    roles: Sequence[models.Role] = ()
    """In `pick`, the roles that someone picked."""

    channels: Sequence[models.Channel] = ()
    """In `pick`, the channels that someone picked."""

    @abc.abstractmethod
    async def pick(
        self, context: interactions.Context, state: S, values: list[str]
    ) -> None:
        """Does the work. `context.update` changes the message.

        Args:
            context: Who picked, and how to answer.
            state: What `build` got.
            values: What the person picked. Phobos has checked that the
                menu offered it. For people, roles and channels, these
                are the IDs, and `self.users` and so on have the rest.
        """

    @overload
    @classmethod
    def build(
        cls: "type[Menu[states.Empty]]",
        state: states.Empty = ...,
        *,
        choices: choices_lib.MenuChoices | None = ...,
        only_for: carrying.Owner = ...,
    ) -> models.SelectMenu: ...
    @overload
    @classmethod
    def build(
        cls,
        state: S,
        *,
        choices: choices_lib.MenuChoices | None = ...,
        only_for: carrying.Owner = ...,
    ) -> models.SelectMenu: ...
    @classmethod
    def build(
        cls,
        state: Any = None,
        *,
        choices: choices_lib.MenuChoices | None = None,
        only_for: carrying.Owner = msgspec.UNSET,
    ) -> models.SelectMenu:
        """Makes a menu for a message. It stands alone in its row.

        Args:
            state: What `pick` gets. Leave it out if the menu carries
                none.
            choices: What to pick from, if the class does not say it.
            only_for: The only person who may pick: a user, a member or
                an ID. Everybody else reads "This is not for you.", and
                no code runs. Without it, everybody who sees the menu
                can use it. It takes 11 of the 100 characters that the
                name and the state have together.

        Raises:
            errors.PayloadTooLargeError: The state is too large.
            errors.ComponentError: A value cannot travel in it, it is
                not clear what people can pick, there are fewer choices
                than `min_values`, or `only_for` is no person.
        """
        if choices is not None and cls.choices:
            raise errors.ComponentError(
                f"The menu {cls.name!r} has its choices already. Remove "
                "them here, or in the class."
            )
        custom_id = carrying.pack(
            cls, state, cls.state_type, only_for=only_for
        )
        return cls._draw(custom_id, choices or cls.choices)

    @classmethod
    def _draw(
        cls, custom_id: str, choices: choices_lib.MenuChoices
    ) -> models.SelectMenu:
        try:
            menu = cls._begin(choices)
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

    @classmethod
    def _begin(cls, choices: choices_lib.MenuChoices) -> models.SelectMenu:
        """Makes a menu that only knows what people can pick.

        Raises:
            ValueError: The choices are missing, wrong, too many or too
                few.
        """
        least, most = cls.min_values, cls.max_values
        options = choices_lib.list_options(choices)
        if cls.channel_types and cls.kind is not MenuKind.CHANNEL:
            raise ValueError(
                "Only a menu for channels can have channel_types. Remove "
                "them, or ask for channels."
            )
        if cls.kind in _FILLED:
            if options:
                raise ValueError(
                    "Discord fills this kind of menu, so remove its choices."
                )
            menu = _FILLED[cls.kind](max_values=most)
            if isinstance(menu, models.ChannelSelect):
                wanted = _list_types(cls.channel_types)
                return msgspec.structs.replace(menu, channel_types=wanted)
            return menu
        if not options:
            raise ValueError(
                "It has no choices. Write them into the class, or give them "
                "to build."
            )
        # If `least` itself is wrong, more choices would not help. The
        # check of the whole menu finds that.
        if len(options) < least <= min(most, _MOST_CHOICES):
            raise ValueError(
                f"People must pick at least {least}, but it offers only "
                f"{len(options)}. Give it more choices, or lower min_values."
            )
        choices_lib.check_defaults(options, most=most)
        # With choices from a database, there can be fewer.
        return models.StringSelect(
            options=options, max_values=min(most, len(options))
        )

    @override
    def fits(self, event: events.InteractionCreate) -> bool:
        return event.data.component_type == models.ComponentType(self.kind)

    @override
    async def receive(
        self, context: interactions.Context, event: events.InteractionCreate
    ) -> None:
        state = carrying.unpack(self, event.data.custom_id, self.state_type)
        values = event.data.values
        if (
            not self.min_values <= len(values) <= self.max_values
            or len(set(values)) < len(values)
            or not set(values) <= self._list_offers(event)
        ):
            raise base.refuse(self, "It does not offer this.")
        found = event.data.resolved
        self.users = choices_lib.find_picked(values, found.users)
        self.roles = choices_lib.find_picked(values, found.roles)
        self.channels = choices_lib.find_picked(values, found.channels)
        await self.pick(context, state, list(values))

    def _list_offers(self, event: events.InteractionCreate) -> set[str]:
        """Returns every value that the code can get."""
        if self.kind in _FILLED:
            found = event.data.resolved
            channels = {
                key: channel
                for key, channel in found.channels.items()
                if not self.channel_types or channel.type in self.channel_types
            }
            return {
                str(key)
                for objects in (found.users, found.roles, channels)
                for key in objects
            }
        options = choices_lib.list_options(
            self.choices
        ) or choices_lib.find_options(event)
        return {option.value for option in options}

    @override
    def validate(self) -> None:
        super().validate()
        base.check_methods(self, "pick", called_by="receive")
        base.check_names(
            self,
            models.StringSelect,
            models.ChannelSelect,
            instead={"custom_id": "name", "options": "choices"},
        )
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


class FunctionMenu[S: models.Model](base.FunctionComponent[S], Menu[S]):
    """A menu made of a function. `components.menu` makes one."""

    def __init__(
        self, function: signatures.Function, settings: hooks_lib.BaseSettings
    ) -> None:
        """Reads the function.

        Raises:
            errors.SignatureError: Phobos could not call the function,
                or it wants another state.
        """
        super().__init__(function, settings, more=(list,))

    @override
    async def pick(
        self, context: interactions.Context, state: S, values: list[str]
    ) -> None:
        picked: Mapping[MenuKind, Sequence[object]] = {
            MenuKind.USER: self.users,
            MenuKind.ROLE: self.roles,
            MenuKind.CHANNEL: self.channels,
        }
        await self._call_function(
            context, state, list(picked.get(self.kind, values))
        )


@overload
def menu(
    name: str,
    placeholder: str = "",
    state_type: None = None,
    *,
    choices: choices_lib.MenuChoices = (),
    min_values: int = 1,
    max_values: int = 1,
    channel_types: Sequence[models.ChannelType] = (),
    **settings: Unpack[hooks_lib.BaseSettings],
) -> Callable[[PickFunction], FunctionMenu[states.Empty]]: ...
@overload
def menu[S: models.Model](
    name: str,
    placeholder: str,
    state_type: type[S],
    *,
    choices: choices_lib.MenuChoices = (),
    min_values: int = 1,
    max_values: int = 1,
    channel_types: Sequence[models.ChannelType] = (),
    **settings: Unpack[hooks_lib.BaseSettings],
) -> Callable[[StatePickFunction[S]], FunctionMenu[S]]: ...
def menu(
    name: str,
    placeholder: str = "",
    state_type: type[Any] | None = None,
    *,
    choices: choices_lib.MenuChoices = (),
    min_values: int = 1,
    max_values: int = 1,
    channel_types: Sequence[models.ChannelType] = (),
    **settings: Unpack[hooks_lib.BaseSettings],
) -> Callable[[signatures.Function], FunctionMenu[Any]]:
    """Makes a menu of the function below it.

        @components.menu("color", "Pick one", choices=["Red", "Blue"])
        async def color(
            context: interactions.Context, picked: list[str]
        ) -> None: ...

    The type of the list says what people pick: `list[str]` for your
    own choices, and `models.User`, `models.Role` or `models.Channel` in
    the place of `str` for a menu that Discord fills. For people and
    roles in one menu, write a class. This does not add it anywhere. The
    `menu` of a bot or a plugin does that too.

    Args:
        name: Comes back with each click. People never see it.
        placeholder: What people read before they pick.
        state_type: The class of the state. The function then gets the
            state before the list. Without it, the menu carries none.
        choices: What people can pick. See `Menu.choices`.
        min_values: How many they must pick.
        max_values: How many they can pick, up to 25.
        channel_types: Which channels to offer. Empty means all.
        **settings: See `hooks.BaseSettings`.

    Raises:
        errors.SignatureError: Phobos could not call the function, or it
            wants something that no menu can give.
    """
    state = (state_type or states.Empty, state_type is not None)
    look = (name, placeholder, choices, min_values, max_values)
    channels, place = channel_types, 1 if state_type is None else 2

    def make(function: signatures.Function) -> FunctionMenu[Any]:
        class Made(FunctionMenu[Any]):
            """`build` looks at the class, so each one has its own."""

            state_type, _takes_state = state
            name, placeholder, choices, min_values, max_values = look
            channel_types = channels
            kind = _read_kind(function, place=place)

        return Made(function, settings)

    return make


def _read_kind(function: signatures.Function, *, place: int) -> MenuKind:
    """Finds out what a function wants people to pick.

    Args:
        function: What stands below the decorator.
        place: Which of its parameters gets the list.

    Raises:
        errors.SignatureError: No menu can give this.
    """
    parameters = signatures.read_parameters(function)
    for parameter in parameters[place : place + 1]:
        # With only one class in the brackets, this finds nothing in a
        # `tuple[str, ...]` or in a list without brackets.
        inside = typing.get_args(parameter.type)
        if len(inside) == 1 and inside[0] in _KINDS:
            return _KINDS[inside[0]]
        if place == 1 and base.is_model(parameter.type):
            base.check_no_state(function)
    before = "the context" if place == 1 else "the context and the state"
    raise errors.SignatureError(
        f"{callables.get_name(function)}: a menu gives a list of what "
        f"somebody picked. Write picked: list[str] after {before}, or "
        "models.User, models.Role or models.Channel in the place of str."
    )


def _list_types(channel_types: object) -> tuple[models.ChannelType, ...]:
    """Refuses what is no list of kinds of channels.

    Raises:
        ValueError: The text says what to write.
    """
    listed = channel_types if choices_lib.is_list(channel_types) else [None]
    found = tuple(
        each for each in listed if isinstance(each, models.ChannelType)
    )
    if len(found) < len(listed):
        raise ValueError(
            "channel_types must be a list, such as "
            "[models.ChannelType.GUILD_TEXT]."
        )
    return found
