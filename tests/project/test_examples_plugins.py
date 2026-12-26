"""The example with plugins runs, against a small Discord."""

import asyncio

from examples import plugins_alone

import fake_discord
from project import test_examples


async def run_once(monkeypatch, api, ada) -> list[str]:
    """Runs the program, and returns the answers to both commands."""
    before = len(api.calls)
    async with fake_discord.FakeGateway() as discord:
        test_examples.connect(monkeypatch, discord, api)
        program = asyncio.create_task(plugins_alone.main(9))
        await fake_discord.until(lambda: len(api.calls) > before)
        await discord.send("MESSAGE_CREATE", ada.write("hello"))
        for name in ("roll", "activity"):
            await discord.send("INTERACTION_CREATE", ada.use(name))
            await fake_discord.until(lambda: ada.tokens[-1] in api.answers)
        program.cancel()
        await asyncio.wait([program])
        assert discord.connection.close_code == 1000
    return [
        api.answers[token]["message"]["content"] for token in ada.tokens[-2:]
    ]


async def test_plugins_work_without_a_bot(monkeypatch) -> None:
    async with fake_discord.FakeREST() as api:
        ada = fake_discord.FakePerson(api)
        for _ in range(2):  # The end has unloaded everything.
            number, told = await run_once(monkeypatch, api, ada)
            assert int(number) in range(1, 7)
            assert told == "1 messages so far"
