"""What is true for every test."""

import pytest

from logs import consoles


@pytest.fixture(autouse=True)
def nobody_chose_colors(monkeypatch) -> None:
    """Forgets what the terminal of a developer says about colors."""
    for name in consoles.ABOUT_COLORS:
        monkeypatch.delenv(name, raising=False)
