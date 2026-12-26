"""Everything that a whole feature can be added to."""

import abc
from collections.abc import Callable, Mapping
import datetime
from typing import Any, Unpack

from phobos import commands
from phobos import components
from phobos import hooks as hooks_lib
from phobos import listeners
from phobos import models
from phobos import tasks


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

    def button[S: models.Model](
        self,
        name: str,
        label: str,
        state_type: type[S],
        *,
        style: models.ButtonStyle = models.ButtonStyle.SECONDARY,
        **settings: Unpack[hooks_lib.BaseSettings],
    ) -> Callable[[components.StateFunction[S]], components.FunctionButton[S]]:
        """Makes a button of the function below it, and adds it.

        Args:
            name: Comes back with each click. People never see it.
            label: What people read on it.
            state_type: The class of the state, such as
                `components.Empty`.
            style: How it looks.
            **settings: See `hooks.BaseSettings`.

        Raises:
            errors.ComponentError: Something in it is wrong, or its name
                is taken.
            errors.SignatureError: Phobos could not call the function.
        """
        return self._adding_component(
            components.button(name, label, state_type, style=style, **settings)
        )

    def form[S: models.Model](
        self,
        name: str,
        title: str,
        state_type: type[S],
        *,
        fields: Mapping[str, components.Field[Any]],
        **settings: Unpack[hooks_lib.BaseSettings],
    ) -> Callable[[components.StateFunction[S]], components.FunctionForm[S]]:
        """Makes a form of the function below it, and adds it.

        Args:
            name: Comes back with the form. People never see it.
            title: What stands above the form.
            state_type: The class of the state, such as
                `components.Empty`.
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

    def every[F: tasks.TimerFunction](
        self, interval: datetime.timedelta
    ) -> Callable[[F], F]:
        """Runs the function below it again and again.

        Args:
            interval: The time from one start to the next one. The first
                run comes after one interval.

        Raises:
            ValueError: The interval is impossible, or the function is
                no `async def` without parameters.
        """
        return self.scheduled(tasks.Every(interval))

    def daily[F: tasks.TimerFunction](
        self, time: datetime.time
    ) -> Callable[[F], F]:
        """Runs the function below it once a day.

        Args:
            time: The time, with a time zone. On Windows, Python
                knows zones such as Europe/Berlin only with the package
                `tzdata`.

        Raises:
            ValueError: The time has no time zone, or the function is no
                `async def` without parameters.
        """
        return self.scheduled(tasks.Daily(time))

    def scheduled[F: tasks.TimerFunction](
        self, schedule: tasks.Schedule
    ) -> Callable[[F], F]:
        """Runs the function below it on any schedule.

        Args:
            schedule: When to run. It can be a class of your own.

        Raises:
            ValueError: The function is no `async def` without
                parameters.
        """

        def add(function: F) -> F:
            self.add_timer(tasks.Timer(schedule, function))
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
