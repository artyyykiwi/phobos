"""Finds the order in which plugins can load."""

from collections.abc import Collection, Sequence
import graphlib
import itertools

from phobos import errors
from phobos.plugins import base


def sort(plugins: Sequence[base.Plugin], loaded: Collection[str]) -> list[str]:
    """Returns the names, so that each one comes after what it needs.

    Args:
        plugins: What should load now.
        loaded: The names of those that are loaded already.

    Raises:
        errors.PluginError: Something is missing, or two need each
            other.
    """
    graph = {plugin.name: tuple(plugin.needs) for plugin in plugins}
    known = {*graph, *loaded}
    for name, needs in graph.items():
        for needed in needs:
            if needed not in known:
                raise errors.PluginError(
                    f"{name!r} needs {needed!r}, but no plugin with this "
                    f"name is loaded.{errors.did_you_mean(needed, known)} "
                    "Load it first."
                )
    try:
        order = [*graphlib.TopologicalSorter(graph).static_order()]
    except graphlib.CycleError as error:
        # Here, each one stands before those that need it.
        circle: list[str] = error.args[1][::-1]
        steps = " and ".join(
            f"{name!r} needs {needed!r}"
            for name, needed in itertools.pairwise(circle)
        )
        raise errors.PluginError(
            f"These plugins wait for each other: {steps}. Take one of the "
            "needs away."
        ) from None
    return [name for name in order if name in graph]
