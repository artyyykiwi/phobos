"""Everything that a whole feature can be added to."""

import abc
from collections.abc import Callable, Mapping, Sequence
import datetime
from typing import Any, Unpack, overload

from phobos import commands
from phobos import components
from phobos import hooks as hooks_lib
from phobos import listeners
from phobos import models
from phobos import signatures
from phobos import tasks
from phobos.plugins import timers


class FeatureHolder(commands.CommandHolder, listeners.Subscriber):
    """Gives all styles to anything that takes every part of a feature.

    A `Scope` starts each part at once. A `Plugin` collects them first,
    and starts them when it loads.
    """

    @abc.abstractmethod
    def add_component(
        self, component: components.Component
    ) -> Callable[[], None]:
        """Adds a button, a menu, pages or a form.

        Args:
            component: An object, not a class.

        Returns:
            A function that removes it again. A second call is fine.

        Raises:
            errors.ComponentError: Something in it is wrong, or its name
                is taken.
        """

    @abc.abstractmethod
    def add_timer(self, timer: tasks.Timer) -> Callable[[], None]:
        """Adds a timer. Nobody else may start it.

        Returns:
            A function that stops it again.
        """

    @overload
    def button(
        self,
        name: str,
        label: str,
        state_type: None = None,
        *,
        style: models.ButtonStyle = models.ButtonStyle.SECONDARY,
        emoji: str | models.PartialEmoji | None = None,
        **settings: Unpack[hooks_lib.BaseSettings],
    ) -> Callable[
        [components.ContextFunction],
        components.FunctionButton[components.Empty],
    ]: ...
    @overload
    def button[S: models.Model](
        self,
        name: str,
        label: str,
        state_type: type[S],
        *,
        style: models.ButtonStyle = models.ButtonStyle.SECONDARY,
        emoji: str | models.PartialEmoji | None = None,
        **settings: Unpack[hooks_lib.BaseSettings],
    ) -> Callable[
        [components.StateFunction[S]], components.FunctionButton[S]
    ]: ...
    def button(
        self,
        name: str,
        label: str,
        state_type: type[Any] | None = None,
        *,
        style: models.ButtonStyle = models.ButtonStyle.SECONDARY,
        emoji: str | models.PartialEmoji | None = None,
        **settings: Unpack[hooks_lib.BaseSettings],
    ) -> Callable[[signatures.Function], components.FunctionButton[Any]]:
        """Makes a button of the function below it, and adds it.

            @app.button("yes", "Delete")
            async def yes(context: interactions.Context) -> None: ...

        Args:
            name: Comes back with each click. People never see it.
            label: What people read on it. It can be empty if there is
                an emoji.
            state_type: The class of the state. The function then gets
                the state after the context. Without it, the button
                carries none.
            style: How it looks.
            emoji: Stands before the label, such as `<:name:id>`.
            **settings: See `hooks.BaseSettings`.

        Raises:
            errors.ComponentError: Something in it is wrong, or its name
                is taken.
            errors.SignatureError: Phobos could not call the function.
        """
        return self._adding_component(
            components.button(
                name,
                label,
                state_type,
                style=style,
                emoji=emoji,
                **settings,
            )
        )

    @overload
    def menu(
        self,
        name: str,
        placeholder: str = "",
        state_type: None = None,
        *,
        choices: components.MenuChoices = (),
        min_values: int = 1,
        max_values: int = 1,
        channel_types: Sequence[models.ChannelType] = (),
        **settings: Unpack[hooks_lib.BaseSettings],
    ) -> Callable[
        [components.PickFunction], components.FunctionMenu[components.Empty]
    ]: ...
    @overload
    def menu[S: models.Model](
        self,
        name: str,
        placeholder: str,
        state_type: type[S],
        *,
        choices: components.MenuChoices = (),
        min_values: int = 1,
        max_values: int = 1,
        channel_types: Sequence[models.ChannelType] = (),
        **settings: Unpack[hooks_lib.BaseSettings],
    ) -> Callable[
        [components.StatePickFunction[S]], components.FunctionMenu[S]
    ]: ...
    def menu(
        self,
        name: str,
        placeholder: str = "",
        state_type: type[Any] | None = None,
        *,
        choices: components.MenuChoices = (),
        min_values: int = 1,
        max_values: int = 1,
        channel_types: Sequence[models.ChannelType] = (),
        **settings: Unpack[hooks_lib.BaseSettings],
    ) -> Callable[[signatures.Function], components.FunctionMenu[Any]]:
        """Makes a menu of the function below it, and adds it.

            @app.menu("color", "Pick a color", choices=["Red", "Blue"])
            async def color(
                context: interactions.Context, picked: list[str]
            ) -> None: ...

        The type of the list says what people pick: `list[str]` for
        your own choices. With `models.User`, `models.Role` or
        `models.Channel` in the place of `str`, Discord fills the menu.

        Args:
            name: Comes back with each click. People never see it.
            placeholder: What people read before they pick.
            state_type: The class of the state. The function then gets
                the state before the list. Without it, the menu carries
                none.
            choices: What people can pick. See `components.Menu`.
            min_values: How many they must pick.
            max_values: How many they can pick, up to 25.
            channel_types: Which channels to offer. Empty means all.
            **settings: See `hooks.BaseSettings`.

        Raises:
            errors.ComponentError: Something in it is wrong, or its name
                is taken.
            errors.SignatureError: Phobos could not call the function.
        """
        return self._adding_component(
            components.menu(
                name,
                placeholder,
                state_type,
                choices=choices,
                min_values=min_values,
                max_values=max_values,
                channel_types=channel_types,
                **settings,
            )
        )

    @overload
    def form(
        self,
        name: str,
        title: str,
        state_type: None = None,
        *,
        fields: Mapping[str, components.Field[Any]],
        **settings: Unpack[hooks_lib.BaseSettings],
    ) -> Callable[
        [components.ContextFunction], components.FunctionForm[components.Empty]
    ]: ...
    @overload
    def form[S: models.Model](
        self,
        name: str,
        title: str,
        state_type: type[S],
        *,
        fields: Mapping[str, components.Field[Any]],
        **settings: Unpack[hooks_lib.BaseSettings],
    ) -> Callable[
        [components.StateFunction[S]], components.FunctionForm[S]
    ]: ...
    def form(
        self,
        name: str,
        title: str,
        state_type: type[Any] | None = None,
        *,
        fields: Mapping[str, components.Field[Any]],
        **settings: Unpack[hooks_lib.BaseSettings],
    ) -> Callable[[signatures.Function], components.FunctionForm[Any]]:
        """Makes a form of the function below it, and adds it.

        Args:
            name: Comes back with the form. People never see it.
            title: What stands above the form.
            state_type: The class of the state. The function then gets
                the state after the context. Without it, the form
                carries none.
            fields: What it asks for. The function gets each answer by
                the name of its field.
            **settings: See `hooks.BaseSettings`.

        Raises:
            errors.ComponentError: Something in it is wrong, or its name
                is taken.
            errors.SignatureError: Phobos could not call the function.
        """
        return self._adding_component(
            components.form(name, title, state_type, fields=fields, **settings)
        )

    def every[F: signatures.Function](
        self,
        interval: datetime.timedelta | None = None,
        **settings: Unpack[tasks.EverySettings],
    ) -> Callable[[F], F]:
        """Runs the function below it again and again.

        There is no context, because nobody has asked for anything. But
        the function can ask for shared values.

        Example:
            @app.every(minutes=5)
            async def save() -> None: ...

        Args:
            interval: The time from one start to the next one. Or write
                it in words, such as `minutes=5`.
            **settings: The words, and `now=True` for a first run at the
                start. That is before the bot is connected. See
                `tasks.EverySettings`.

        Raises:
            errors.SignatureError: A shared value is written the wrong
                way.
            ValueError: The interval is impossible or missing, or the
                function is no `async def`, or it asks for something
                that is not shared.
        """
        return self.scheduled(tasks.Every(interval, **settings))

    def daily[F: signatures.Function](
        self, time: datetime.time
    ) -> Callable[[F], F]:
        """Runs the function below it once a day.

        It can ask for shared values, as with `every`.

        Args:
            time: The time, with a time zone. On Windows, Python
                knows zones such as Europe/Berlin only with the package
                `tzdata`.

        Raises:
            errors.SignatureError: A shared value is written the wrong
                way.
            ValueError: The time has no time zone, or the function is no
                `async def`, or it asks for something that is not
                shared.
        """
        return self.scheduled(tasks.Daily(time))

    def scheduled[F: signatures.Function](
        self, schedule: tasks.Schedule
    ) -> Callable[[F], F]:
        """Runs the function below it on any schedule.

        It can ask for shared values, as with `every`.

        Args:
            schedule: When to run. It can be a class of your own.

        Raises:
            errors.SignatureError: A shared value is written the wrong
                way.
            ValueError: The function is no `async def`, or it asks for
                something that is not shared.
        """

        def add(function: F) -> F:
            self.add_timer(timers.make_timer(schedule, function))
            return function

        return add

    def _adding_component[F, C: components.Component](
        self, make: Callable[[F], C]
    ) -> Callable[[F], C]:
        """Joins making a component and adding it."""

        def make_and_add(function: F) -> C:
            component = make(function)
            self.add_component(component)
            return component

        return make_and_add
