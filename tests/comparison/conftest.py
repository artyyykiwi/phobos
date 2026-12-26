"""What several test files share."""

import pytest

from comparison import fake_pages


@pytest.fixture
def comparison(tmp_path, monkeypatch, capsys) -> fake_pages.Comparison:
    """A made-up Discord, and classes that fit it."""
    return fake_pages.Comparison(
        fake_pages.Clones(tmp_path), monkeypatch, capsys
    )
