"""What people write by mistake in the place of a listener or an event."""

from collections.abc import Callable

import pytest

from phobos import bot
from phobos import errors
from phobos import events
from phobos import listeners
from phobos import plugins

SUBSCRIBERS: dict[str, Callable[[], listeners.Subscriber]] = {
    "dispatcher": listeners.Dispatcher,
    "plugin": lambda: plugins.Plugin("greeter"),
    "bot": lambda: bot.Bot("token"),
}


@pytest.fixture(params=SUBSCRIBERS)
def subscriber(request) -> listeners.Subscriber:
    """Returns everything that takes listeners, one after the other."""
    return SUBSCRIBERS[request.param]()


async def on_message(event: events.MessageCreate) -> None: ...


async def welcome(event: events.GuildMemberAdd) -> None: ...


@pytest.mark.parametrize(
    ("function", "name"), [(on_message, "on_message"), (welcome, "welcome")]
)
def test_a_function_in_add_listener_says_what_to_write(
    subscriber, function, name
) -> None:
    with pytest.raises(errors.ListenerError) as caught:
        subscriber.add_listener(function)

    assert str(caught.value) == (
        f"{name} is a function, and add_listener takes an object such as "
        "Greeter(). Write @app.listen() above the function, or call subscribe "
        f"with the event, such as app.subscribe(events.MessageCreate, {name})."
    )


@pytest.mark.parametrize("wrong", ["on_message", {}, object(), 5], ids=repr)
def test_something_else_in_add_listener_is_an_error(subscriber, wrong) -> None:
    with pytest.raises(errors.ListenerError) as caught:
        subscriber.add_listener(wrong)

    assert str(caught.value) == (
        f"{type(wrong).__name__} is no listener. Let the class extend "
        "listeners.Listener."
    )


@pytest.mark.parametrize(
    ("name", "event"),
    [
        ("on_message", "MessageCreate"),
        ("message", "MessageCreate"),
        ("MESSAGE_DELETE", "MessageDelete"),
        ("on_member_join", "GuildMemberAdd"),
        ("ready", "Ready"),
        ("fire", "MessageCreate"),
    ],
)
def test_the_name_of_an_event_says_which_class_to_write(
    subscriber, name, event
) -> None:
    text = (
        f"listen takes the class of an event, but {name!r} is a text. Write "
        f"listen(events.{event})."
    )

    with pytest.raises(errors.ListenerError) as caught:
        subscriber.listen(name)
    assert str(caught.value) == text

    with pytest.raises(errors.ListenerError) as caught:
        listeners.listen(name)
    assert str(caught.value) == text


@pytest.mark.parametrize("name", ["on_message", "message", "raw_message"])
def test_a_tool_can_ask_which_event_a_name_means(name) -> None:
    assert listeners.guess_event(name) is events.MessageCreate


def test_a_name_like_no_event_means_none() -> None:
    assert listeners.guess_event("on_fire") is None
