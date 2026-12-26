"""Six ways to write a handler, and all of them hear the same event."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
import gc
import logging
import typing
from typing import override
import weakref

import pytest

from phobos import errors
from phobos import events
from phobos import listeners
from phobos import models
from phobos import shared

if typing.TYPE_CHECKING:
    # Python never runs this line, so the name does not exist.
    from phobos import events as only_for_types


def message(content: str = "hi") -> events.MessageCreate:
    raw = (
        b'{"id": "1", "channel_id": "2", "content": "%s",'
        b' "author": {"id": "3"}}' % content.encode()
    )
    event = events.decode("MESSAGE_CREATE", raw)
    assert isinstance(event, events.MessageCreate)
    return event


def deleted() -> events.Event:
    return events.decode("MESSAGE_DELETE", b'{"id": "1", "channel_id": "2"}')


@pytest.fixture
def dispatcher() -> listeners.Dispatcher:
    return listeners.Dispatcher()


async def send(dispatcher: listeners.Dispatcher, *sent: events.Event) -> None:
    """Sends events and waits until every handler is done."""
    for event in sent:
        dispatcher.dispatch(event)
    await dispatcher.finish(seconds=5)


class Database:
    """A shared value."""


async def test_one_message_reaches_all_six_styles(dispatcher) -> None:
    heard = []

    @dispatcher.listen(events.MessageCreate)
    async def with_type(event: events.MessageCreate) -> None:
        heard.append(("decorator", event))

    @dispatcher.listen
    async def with_annotation(event: events.MessageCreate) -> None:
        heard.append(("annotation", event))

    @dispatcher.listen()
    async def with_brackets(event: events.MessageCreate) -> None:
        heard.append(("decorator with brackets", event))

    class Marked(listeners.Listener):
        @listeners.listen(events.MessageCreate)
        async def any_name(self, event: events.MessageCreate) -> None:
            heard.append(("marked", event))

        @listeners.listen
        async def other_name(self, event: events.MessageCreate) -> None:
            heard.append(("marked by annotation", event))

        @listeners.listen()
        async def third_name(self, event: events.MessageCreate) -> None:
            heard.append(("marked with brackets", event))

    class Named(listeners.NamedListener):
        async def on_message_create(self, event: events.MessageCreate) -> None:
            heard.append(("named", event))

    class OnMessage(listeners.EventHandler[events.MessageCreate]):
        event_type = events.MessageCreate

        @override
        async def handle(self, event: events.MessageCreate) -> None:
            heard.append(("one class", event))

    async def plain(event: events.MessageCreate) -> None:
        heard.append(("plain", event))

    dispatcher.add_listener(Marked())
    dispatcher.add_listener(Named())
    dispatcher.add_listener(OnMessage())
    dispatcher.subscribe(events.MessageCreate, plain)
    event = message()
    await send(dispatcher, event, deleted())

    assert all(got is event for _, got in heard)
    assert sorted(style for style, _ in heard) == [
        "annotation",
        "decorator",
        "decorator with brackets",
        "marked",
        "marked by annotation",
        "marked with brackets",
        "named",
        "one class",
        "plain",
    ]


async def test_a_group_receives_its_subclasses(dispatcher) -> None:
    heard = []

    @dispatcher.listen
    async def group(event: events.MessageEvent) -> None:
        heard.append(type(event))

    @dispatcher.listen(events.Event)
    async def everything(event: events.Event) -> None:
        heard.append("any")

    await send(
        dispatcher, message(), deleted(), events.decode("RESUMED", b"{}")
    )

    assert heard.count("any") == 3
    assert events.MessageCreate in heard
    assert events.MessageDelete in heard
    assert len(heard) == 5


async def test_the_returned_function_removes_the_handler(dispatcher) -> None:
    heard = []

    async def greet(event) -> None:
        heard.append(event)

    remove = dispatcher.subscribe(events.MessageCreate, greet)
    remove_second = dispatcher.subscribe(events.MessageCreate, greet)
    await send(dispatcher, message())
    remove()
    remove()  # Twice is harmless, and the second one stays.
    await send(dispatcher, message())
    remove_second()
    await send(dispatcher, message())

    assert len(heard) == 3
    assert dispatcher.handlers == ()


async def test_a_removed_handler_does_not_start_any_more(dispatcher) -> None:
    heard = []

    async def greet(event) -> None:
        heard.append(event)

    remove = dispatcher.subscribe(events.MessageCreate, greet)
    dispatcher.dispatch(message())
    remove()
    await dispatcher.finish(seconds=5)

    assert heard == []


async def test_a_handler_of_your_own_kind_decides_itself(dispatcher) -> None:
    class Quiet(listeners.Handler):
        """Skips some messages, before anything is opened for them."""

        @override
        async def run(self, event, values) -> None:
            if event.content != "secret":
                await super().run(event, values)

    heard = []

    async def greet(event: events.MessageCreate) -> None:
        heard.append(event.content)

    quiet = Quiet(events.MessageCreate, greet)
    remove = dispatcher.add(quiet)
    assert dispatcher.handlers == (quiet,)
    await send(dispatcher, message("hi"), message("secret"))
    assert heard == ["hi"]

    remove()
    remove()
    await send(dispatcher, message("later"))
    assert heard == ["hi"]
    assert dispatcher.handlers == ()


async def test_a_handler_can_remove_itself(dispatcher) -> None:
    # With eager tasks, a handler already runs while others are started.
    asyncio.get_running_loop().set_task_factory(asyncio.eager_task_factory)
    heard = []

    async def once(event) -> None:
        heard.append("once")
        remove()

    async def always(event) -> None:
        heard.append("always")

    remove = dispatcher.subscribe(events.MessageCreate, once)
    dispatcher.subscribe(events.MessageCreate, always)
    await send(dispatcher, message(), message())

    assert heard == ["once", "always", "always"]


async def test_removing_a_listener_removes_all_its_handlers(
    dispatcher,
) -> None:
    class Greeter(listeners.NamedListener):
        async def on_message_create(self, event) -> None: ...
        async def on_message_delete(self, event) -> None: ...

    remove = dispatcher.add_listener(Greeter())

    assert [handler.name for handler in dispatcher.handlers] == [
        f"{Greeter.__qualname__.rpartition('.')[2]}.{name}"
        for name in ("on_message_create", "on_message_delete")
    ]
    remove()
    assert dispatcher.handlers == ()


async def test_a_misspelt_name_raises_and_suggests(dispatcher) -> None:
    class Greeter(listeners.NamedListener):
        async def on_message_delete(self, event) -> None: ...
        async def on_mesage_create(self, event) -> None: ...

    with pytest.raises(errors.ListenerError) as caught:
        dispatcher.add_listener(Greeter())

    assert str(caught.value) == (
        "Greeter.on_mesage_create fits no event. "
        "Did you mean on_message_create?"
    )
    assert dispatcher.handlers == ()


async def test_the_name_from_discord_py_gets_the_right_hint(
    dispatcher,
) -> None:
    class Greeter(listeners.NamedListener):
        async def on_message(self, event) -> None: ...

    with pytest.raises(errors.ListenerError, match="on_message_create"):
        dispatcher.add_listener(Greeter())


async def test_a_name_like_no_event_says_what_to_do(dispatcher) -> None:
    class Greeter(listeners.NamedListener):
        async def on_fire(self, event) -> None: ...

    with pytest.raises(errors.ListenerError, match=r"on_fire .*Rename"):
        dispatcher.add_listener(Greeter())


def test_a_class_in_the_place_of_an_object_says_what_to_write(
    dispatcher,
) -> None:
    class Greeter(listeners.NamedListener):
        async def on_ready(self, event) -> None: ...

    with pytest.raises(errors.ListenerError, match=r"such as Greeter\(\)"):
        dispatcher.add_listener(Greeter)


async def test_a_name_for_one_event_and_a_type_for_another(dispatcher) -> None:
    class Greeter(listeners.NamedListener):
        async def on_channel_create(self, event: events.ChannelCreate): ...
        async def on_message_create(self, event: events.MessageDelete): ...

    with pytest.raises(errors.ListenerError) as caught:
        dispatcher.add_listener(Greeter())

    text = str(caught.value)
    assert "Greeter.on_message_create" in text
    assert "MessageCreate" in text
    assert "MessageDelete" in text
    # The half that was fine must not stay behind.
    assert dispatcher.handlers == ()


class HasContent(typing.Protocol):
    """Anything with text."""

    content: str


async def test_a_wider_type_is_fine(dispatcher) -> None:
    async def group(event: events.MessageEvent) -> None: ...
    async def by_model(event: models.Message) -> None: ...
    async def by_protocol(event: HasContent) -> None: ...
    async def two(event: events.MessageCreate | events.MessageDelete): ...
    async def anything(event: object) -> None: ...
    async def unknown(event: typing.Any) -> None: ...
    async def generic[E: events.MessageEvent](event: E) -> None: ...
    async def narrow(event: events.MessageCreate) -> None: ...

    async def no_event(event: models.User) -> None: ...

    for function in (
        group,
        by_model,
        by_protocol,
        two,
        anything,
        unknown,
        generic,
    ):
        dispatcher.subscribe(events.MessageCreate, function)
    with pytest.raises(errors.ListenerError, match=r"narrow .*MessageCreate"):
        dispatcher.subscribe(events.MessageEvent, narrow)
    with pytest.raises(errors.ListenerError, match=r"no_event .*User"):
        dispatcher.subscribe(events.MessageCreate, no_event)


@pytest.mark.parametrize(
    ("annotation", "text"),
    [
        (list[events.MessageCreate], "MessageCreate.*list"),
        (type[events.MessageCreate], "MessageCreate.*type"),
        (typing.Literal["x"], "'event'.*no class"),
    ],
)
async def test_a_named_method_needs_an_event_type_that_fits(
    dispatcher, annotation, text
) -> None:
    class Greeter(listeners.NamedListener):
        async def on_message_create(self, event: annotation) -> None: ...

    with pytest.raises(
        errors.PhobosError, match=rf"on_message_create.*{text}"
    ):
        dispatcher.add_listener(Greeter())
    assert dispatcher.handlers == ()


@pytest.mark.parametrize("wrong", [models.User, str, "MESSAGE_CREATE"])
async def test_only_event_classes_can_be_heard(dispatcher, wrong) -> None:
    async def greet(event) -> None: ...

    with pytest.raises(errors.ListenerError, match=r"greet .*no event class"):
        dispatcher.subscribe(wrong, greet)
    assert dispatcher.handlers == ()


async def test_a_method_in_a_class_needs_the_marker(dispatcher) -> None:
    # The class is not finished here, so nobody can pass `self`.
    with pytest.raises(errors.SignatureError, match=r"listeners\.listen"):

        class Greeter:
            @dispatcher.listen(events.MessageCreate)
            async def greet(self, event: events.MessageCreate) -> None: ...

    assert dispatcher.handlers == ()


async def no_type(event) -> None: ...
async def no_event(event: int) -> None: ...
async def two_events(
    event: events.MessageCreate | events.MessageDelete,
) -> None: ...
async def hidden(event: "only_for_types.MessageCreate") -> None: ...
def not_async(event: events.MessageCreate) -> None: ...


@pytest.mark.parametrize(
    ("function", "text"),
    [
        (no_type, r"no_type: .*event class.*@listen\(events"),
        (no_event, r"no_event: .*event class.*@listen\(events"),
        (two_events, r"two_events: .*event class.*@listen\(events"),
        (hidden, "hidden: .*'only_for_types'.*'event'.*top of the file"),
        (not_async, "not_async: .*async def"),
    ],
)
async def test_an_annotation_must_name_one_event(
    dispatcher, function, text
) -> None:
    with pytest.raises(errors.PhobosError, match=text):
        dispatcher.listen(function)


async def test_the_marker_is_only_for_methods() -> None:
    # A marked function outside a class would never run.
    async def greet(event: events.MessageCreate) -> None: ...

    with pytest.raises(errors.ListenerError, match=r"greet .*method"):
        listeners.listen(events.MessageCreate)(greet)


async def test_a_listener_that_hears_nothing_raises(dispatcher) -> None:
    class Greeter(listeners.Listener):
        async def on_message_create(self, event) -> None: ...

    with pytest.raises(errors.ListenerError, match=r"Greeter .*no handler"):
        dispatcher.add_listener(Greeter())


async def test_an_event_handler_needs_its_event_type(dispatcher) -> None:
    class OnMessage(listeners.EventHandler[events.MessageCreate]):
        @override
        async def handle(self, event: events.MessageCreate) -> None: ...

    with pytest.raises(errors.ListenerError, match=r"OnMessage.*event_type ="):
        dispatcher.add_listener(OnMessage())


async def test_a_subclass_replaces_one_handler_and_keeps_the_rest(
    dispatcher,
) -> None:
    heard = []

    class Greeter(listeners.Listener):
        @listeners.listen(events.MessageCreate)
        async def greet(self, event: events.MessageCreate) -> None:
            heard.append("old greet")

        @listeners.listen(events.MessageDelete)
        @listeners.listen(events.MessageCreate)
        async def count(self, event: events.MessageEvent) -> None:
            heard.append("count")

        @listeners.listen(events.MessageCreate)
        async def wave(self, event: events.MessageEvent) -> None:
            heard.append("old wave")

    class Louder(Greeter):
        @override
        async def greet(self, event: events.MessageCreate) -> None:
            heard.append("new greet")

        @override
        @listeners.listen(events.MessageDelete)
        async def wave(self, event: events.MessageEvent) -> None:
            heard.append("new wave")

    dispatcher.add_listener(Louder())
    await send(dispatcher, message())
    assert sorted(heard) == ["count", "new greet"]

    heard.clear()
    await send(dispatcher, deleted())
    assert sorted(heard) == ["count", "new wave"]


async def test_named_methods_are_inherited_and_can_be_mixed(
    dispatcher,
) -> None:
    heard = []

    class Greeter(listeners.NamedListener):
        on_duty = True  # Only methods are handlers.

        async def on_message_create(self, event) -> None:
            heard.append("old")

        async def on_message_delete(self, event) -> None:
            heard.append("deleted")

    class Louder(Greeter):
        @override
        async def on_message_create(self, event) -> None:
            heard.append("new")

        @listeners.listen(events.MessageCreate)
        async def on_any_message(self, event: events.MessageCreate) -> None:
            heard.append("marked")

        @listeners.listen
        async def on_any_loss(self, event: events.MessageDelete) -> None:
            heard.append("marked by annotation")

    dispatcher.add_listener(Louder())
    await send(dispatcher, message(), deleted())

    assert sorted(heard) == [
        "deleted",
        "marked",
        "marked by annotation",
        "new",
    ]


async def test_a_failing_handler_is_logged_and_the_others_run(
    dispatcher, caplog
) -> None:
    heard = []

    @dispatcher.listen
    async def broken(event: events.MessageCreate) -> None:
        raise LookupError("no such song")

    @dispatcher.listen
    async def fine(event: events.MessageCreate) -> None:
        heard.append(event.content)

    with caplog.at_level(logging.ERROR, logger="phobos.listeners"):
        await send(dispatcher, message("private words"), message("again"))

    assert heard == ["private words", "again"]
    assert len(caplog.records) == 2
    record = caplog.records[0]
    assert "broken" in record.message
    assert "MessageCreate" in record.message
    assert "private words" not in caplog.text
    assert record.exc_info is not None
    assert record.exc_info[0] is LookupError


async def test_a_handler_that_dies_with_another_task_is_logged(
    dispatcher, caplog
) -> None:
    # Nobody asked this handler to stop, so it failed.
    song = asyncio.create_task(asyncio.Event().wait())

    @dispatcher.listen
    async def play(event: events.MessageCreate) -> None:
        await song

    dispatcher.dispatch(message())
    await asyncio.sleep(0)
    song.cancel()
    await dispatcher.finish(seconds=5)

    (record,) = caplog.records
    assert "play failed on MessageCreate" in record.message


async def test_a_slow_handler_does_not_delay_the_next_event(
    dispatcher,
) -> None:
    first_may_end = asyncio.Event()
    heard = []

    @dispatcher.listen
    async def greet(event: events.MessageCreate) -> None:
        if event.content == "first":
            await first_may_end.wait()
        else:
            first_may_end.set()
        heard.append(event.content)

    await send(dispatcher, message("first"), message("second"))

    assert heard == ["second", "first"]


async def test_finish_waits_for_running_handlers(dispatcher, caplog) -> None:
    ended = []

    @dispatcher.listen
    async def slow(event: events.MessageCreate) -> None:
        for _ in range(5):
            await asyncio.sleep(0)
        ended.append(event)

    dispatcher.dispatch(message())
    await dispatcher.finish()

    assert len(ended) == 1
    assert not caplog.records
    await dispatcher.finish(seconds=5)  # Nothing runs, so this is quick.


async def test_finish_stops_what_takes_too_long(dispatcher, caplog) -> None:
    ended = []

    @dispatcher.listen
    async def stuck(event: events.MessageCreate) -> None:
        try:
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            ended.append("cleaned up")

    dispatcher.dispatch(message())
    async with asyncio.timeout(5):
        await dispatcher.finish(seconds=0.1)

    assert ended == ["cleaned up"]
    (record,) = caplog.records  # To be stopped is no failure.
    assert "stuck" in record.message


async def test_an_error_in_a_stopped_handler_is_logged_too(
    dispatcher, caplog
) -> None:
    @dispatcher.listen
    async def stuck(event: events.MessageCreate) -> None:
        try:
            await asyncio.Event().wait()
        finally:
            raise LookupError("in the cleanup")

    dispatcher.dispatch(message())
    await dispatcher.finish(seconds=0.1)

    stopped, failed = caplog.records
    assert "stuck needed more than 0.1 seconds" in stopped.message
    assert "stuck failed on MessageCreate" in failed.message


async def test_finish_waits_for_handlers_that_a_handler_started(
    dispatcher,
) -> None:
    class LevelUp(events.Event):
        """One of the bot's own events."""

    saved = []

    @dispatcher.listen
    async def count(event: events.MessageCreate) -> None:
        await asyncio.sleep(0)
        dispatcher.dispatch(LevelUp())

    @dispatcher.listen
    async def save(event: LevelUp) -> None:
        for _ in range(5):
            await asyncio.sleep(0)
        saved.append(event)

    dispatcher.dispatch(message())
    await dispatcher.finish(seconds=5)

    assert len(saved) == 1


async def test_finish_ends_when_a_handler_refuses_to_stop(
    dispatcher, caplog
) -> None:
    may_end = asyncio.Event()

    @dispatcher.listen
    async def stubborn(event: events.MessageCreate) -> None:
        while not may_end.is_set():
            with contextlib.suppress(asyncio.CancelledError):
                await may_end.wait()

    dispatcher.dispatch(message())
    try:
        async with asyncio.timeout(5):
            await dispatcher.finish(seconds=0.05)
    finally:
        may_end.set()

    asked, gave_up = caplog.records
    assert "stubborn" in asked.message
    assert "stubborn" in gave_up.message
    assert gave_up.levelno == logging.ERROR


async def test_a_finished_handler_leaves_nothing_in_memory(dispatcher) -> None:
    left = []

    @dispatcher.listen
    async def greet(event: events.MessageCreate) -> None:
        left.append(weakref.ref(asyncio.current_task()))

    await send(dispatcher, message(), message())
    gc.collect()

    assert [task() for task in left] == [None, None]


async def test_a_handler_can_stop_the_bot(dispatcher) -> None:
    ended = []

    @dispatcher.listen
    async def stop(event: events.MessageCreate) -> None:
        await dispatcher.finish(seconds=60)
        ended.append("stopped")

    dispatcher.dispatch(message())
    async with asyncio.timeout(5):
        while not ended:
            await asyncio.sleep(0)


async def test_wait_for_returns_the_event_that_fits(dispatcher) -> None:
    waiting = asyncio.create_task(
        dispatcher.wait_for(
            events.MessageCreate,
            lambda event: event.content == "yes",
            seconds=5,
        )
    )
    await asyncio.sleep(0)
    await send(dispatcher, message("no"), deleted(), message("yes"))

    assert (await waiting).content == "yes"
    assert dispatcher.handlers == ()


async def test_wait_for_takes_any_event_without_a_check(dispatcher) -> None:
    waiting = asyncio.create_task(
        dispatcher.wait_for(events.MessageEvent, seconds=5)
    )
    await asyncio.sleep(0)
    dispatcher.dispatch(deleted())

    assert isinstance(await waiting, events.MessageDelete)


async def test_wait_for_removes_its_handler_after_a_timeout(
    dispatcher,
) -> None:
    with pytest.raises(TimeoutError):
        await dispatcher.wait_for(events.MessageCreate, seconds=0.01)

    assert dispatcher.handlers == ()


async def test_wait_for_removes_its_handler_after_an_error(dispatcher) -> None:
    def broken(event: events.MessageCreate) -> bool:
        raise LookupError("in the check")

    waiting = asyncio.create_task(
        dispatcher.wait_for(events.MessageCreate, broken, seconds=5)
    )
    await asyncio.sleep(0)
    assert len(dispatcher.handlers) == 1
    dispatcher.dispatch(message())

    with pytest.raises(LookupError, match="in the check"):
        await waiting
    assert dispatcher.handlers == ()


async def test_wait_for_removes_its_handler_when_cancelled(dispatcher) -> None:
    waiting = asyncio.create_task(
        dispatcher.wait_for(events.MessageCreate, seconds=5)
    )
    await asyncio.sleep(0)
    assert len(dispatcher.handlers) == 1
    waiting.cancel()
    await asyncio.wait([waiting])

    assert waiting.cancelled()
    assert dispatcher.handlers == ()


async def test_a_stream_yields_events_in_order(dispatcher) -> None:
    heard = []
    with dispatcher.stream(events.MessageCreate) as messages:
        for number in range(100):
            dispatcher.dispatch(message(str(number)))
        async with asyncio.timeout(5):
            async for event in messages:
                heard.append(event.content)
                if event.content == "99":
                    break

    assert heard == [str(number) for number in range(100)]
    assert dispatcher.handlers == ()


async def test_a_stream_removes_its_handler_after_an_error(dispatcher) -> None:
    with pytest.raises(LookupError):
        with dispatcher.stream(events.MessageCreate):
            assert len(dispatcher.handlers) == 1
            raise LookupError

    assert dispatcher.handlers == ()


async def test_a_loop_ends_when_its_stream_is_closed(dispatcher) -> None:
    async def read(messages: listeners.Stream[events.MessageCreate]) -> int:
        return len([event async for event in messages])

    with dispatcher.stream(events.MessageCreate) as messages:
        readers = [asyncio.create_task(read(messages)) for _ in range(2)]
        await asyncio.sleep(0)
        await send(dispatcher, message())

    async with asyncio.timeout(5):
        assert sorted([await reader for reader in readers]) == [0, 1]
        assert await read(messages) == 0


async def test_handlers_get_shared_values(dispatcher) -> None:
    got = []
    log = []

    @contextlib.asynccontextmanager
    async def open_list() -> AsyncGenerator[list[str]]:
        try:
            yield log
        except LookupError:
            log.append("saw the error")
            raise
        finally:
            log.append("closed")

    class Greeter(listeners.Listener):
        @listeners.listen(events.MessageCreate)
        async def greet(
            self,
            event: events.MessageCreate,
            database: shared.Shared[Database],
        ) -> None:
            got.append(database)

    @dispatcher.listen
    async def fails(
        event: events.MessageCreate, current: shared.Shared[list]
    ) -> None:
        raise LookupError

    database = Database()
    dispatcher.add_listener(Greeter())
    dispatcher.shared.put(Database, database)
    dispatcher.shared.put_opener(list, open_list)
    await send(dispatcher, message())

    assert got == [database]
    assert log == ["saw the error", "closed"]


async def test_two_parts_can_use_the_same_values() -> None:
    values = shared.Values()

    assert listeners.Dispatcher(shared=values).shared is values


async def test_missing_shared_values_are_known_before_the_start(
    dispatcher,
) -> None:
    @dispatcher.listen
    async def greet(
        event: events.MessageCreate, database: shared.Shared[Database]
    ) -> None: ...

    (text,) = dispatcher.list_missing()

    assert "greet wants 'database', but no Database was shared." in text
    dispatcher.shared.put(Database, Database())
    assert dispatcher.list_missing() == []


async def test_every_style_works_on_anything_that_can_subscribe() -> None:
    # A plugin collects its handlers first and adds them when it loads.
    class Collector(listeners.Subscriber):
        def __init__(self) -> None:
            self.kinds: list[type[events.Event]] = []

        @override
        def subscribe(self, event_type, function):
            self.kinds.append(event_type)
            return lambda: self.kinds.remove(event_type)

    class Named(listeners.NamedListener):
        async def on_message_create(self, event) -> None: ...

    collector = Collector()
    remove = collector.add_listener(Named())

    @collector.listen(events.MessageDelete)
    async def by_type(event: events.MessageDelete) -> None: ...

    @collector.listen
    async def by_annotation(event: events.MessageUpdate) -> None: ...

    assert collector.kinds == [
        events.MessageCreate,
        events.MessageDelete,
        events.MessageUpdate,
    ]
    remove()
    assert len(collector.kinds) == 2


async def test_your_own_events_work_too(dispatcher) -> None:
    class LevelUp(events.Event):
        level = 5

    heard = []

    @dispatcher.listen
    async def cheer(event: LevelUp) -> None:
        heard.append(event.level)

    await send(dispatcher, LevelUp())

    assert heard == [5]
