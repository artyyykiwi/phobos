"""Keeps the films. The pages show it from line 3 on."""

import dataclasses
import sqlite3

from phobos import errors

GENRES = ("Comedy", "Adventure", "Horror", "Animation", "Other")

TABLES = """
CREATE TABLE IF NOT EXISTS films (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    genre TEXT NOT NULL,
    minutes INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS votes (
    film INTEGER NOT NULL REFERENCES films ON DELETE CASCADE,
    user INTEGER NOT NULL,
    PRIMARY KEY (film, user)
);
CREATE TABLE IF NOT EXISTS comments (
    film INTEGER NOT NULL REFERENCES films ON DELETE CASCADE,
    text TEXT NOT NULL
);
"""


@dataclasses.dataclass
class Film:
    """A film that somebody wants to see."""

    number: int
    title: str
    genre: str
    minutes: int
    votes: set[int]
    comments: list[str]


class Films:
    """The list of films, in a file."""

    def __init__(self, path: str) -> None:
        """Opens the file, or makes a new one."""
        self._database = sqlite3.connect(path)
        self._database.execute("PRAGMA foreign_keys = ON")
        self._database.executescript(TABLES)

    def add(self, title: str, genre: str, minutes: int) -> Film:
        """Puts a new film on the list."""
        with self._database:
            (number,) = self._database.execute(
                "INSERT INTO films (title, genre, minutes) "
                "VALUES (?, ?, ?) RETURNING number",
                (title, genre, minutes),
            ).fetchone()
        return self.find(number)

    def find(self, number: int) -> Film:
        """Returns a film, or tells the person that it is not there."""
        row = self._database.execute(
            "SELECT title, genre, minutes FROM films WHERE number = ?",
            (number,),
        ).fetchone()
        if row is None:
            raise errors.CheckFailedError("This film is not on the list.")
        title, genre, minutes = row
        votes = self._database.execute(
            "SELECT user FROM votes WHERE film = ?", (number,)
        )
        comments = self._database.execute(
            "SELECT text FROM comments WHERE film = ?", (number,)
        )
        return Film(
            number=number,
            title=title,
            genre=genre,
            minutes=minutes,
            votes={user for (user,) in votes},
            comments=[text for (text,) in comments],
        )

    def remove(self, number: int) -> None:
        """Takes a film off the list, with its votes and comments."""
        with self._database:
            self._database.execute(
                "DELETE FROM films WHERE number = ?", (number,)
            )

    def search(self, text: str = "", genre: str | None = None) -> list[Film]:
        """Returns the films that fit, those with many votes first."""
        rows = self._database.execute("SELECT number FROM films").fetchall()
        found = [
            film
            for film in (self.find(number) for (number,) in rows)
            if text.casefold() in film.title.casefold()
            and genre in (None, film.genre)
        ]
        return sorted(found, key=lambda film: len(film.votes), reverse=True)

    def vote(self, number: int, user_id: int) -> None:
        """Counts a vote. The second one of a person takes it back."""
        votes = self.find(number).votes
        with self._database:
            if user_id in votes:
                self._database.execute(
                    "DELETE FROM votes WHERE film = ? AND user = ?",
                    (number, user_id),
                )
            else:
                self._database.execute(
                    "INSERT INTO votes (film, user) VALUES (?, ?)",
                    (number, user_id),
                )

    def comment(self, number: int, text: str) -> None:
        """Keeps what somebody thinks about a film."""
        self.find(number)
        with self._database:
            self._database.execute(
                "INSERT INTO comments (film, text) VALUES (?, ?)",
                (number, text),
            )
