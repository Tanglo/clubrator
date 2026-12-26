"""Keeps sessions in a SQLite database file."""

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
from dataclasses import fields
from datetime import date
from os import PathLike
from pathlib import Path

from clubrator.core.models import Session, Shot, SwingType

# Marks the file as Clubrator's, so other SQLite files are not changed by mistake.
_APPLICATION_ID = 0x436C7562  # "Club"
# Raise this whenever _SCHEMA changes, including when Shot gains a field.
_SCHEMA_VERSION = 1
_SCHEMA = f"""
BEGIN;
PRAGMA application_id = {_APPLICATION_ID};
PRAGMA user_version = {_SCHEMA_VERSION};
CREATE TABLE sessions (
    id INTEGER PRIMARY KEY,
    date TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    notes TEXT,
    UNIQUE (date, sequence)
);
CREATE TABLE shots (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions (id) ON DELETE CASCADE,
    number INTEGER NOT NULL,
    club TEXT NOT NULL,
    carry_range_m REAL,
    flat_carry_range_m REAL,
    carry_premium_m REAL,
    flat_carry_premium_m REAL,
    total_range_m REAL,
    flat_total_range_m REAL,
    total_premium_m REAL,
    flat_total_premium_m REAL,
    apex_range_m REAL,
    apex_premium_m REAL,
    ball_speed_range_kph REAL,
    ball_speed_premium_kph REAL,
    launch_angle_range_deg REAL,
    launch_angle_premium_deg REAL,
    curve REAL,
    strokes_gained_raw TEXT,
    launch_direction_raw TEXT,
    from_centre_raw TEXT,
    proximity_to_hole_raw TEXT,
    target_raw TEXT,
    swing TEXT
);
CREATE INDEX shots_by_session ON shots (session_id);
COMMIT;
"""
_SHOT_COLUMNS = tuple(field.name for field in fields(Shot))


class DatabaseError(Exception):
    """A database file could not be used."""


def create_database(path: str | PathLike[str]) -> None:
    """Create a blank database. An existing file is never overwritten.

    Args:
        path: The file to create, in a folder that exists.

    Raises:
        FileExistsError: There is already a file at the path.
        OSError: The file cannot be created.
        DatabaseError: The file was created, but the database could not be set up.
    """
    path = Path(path)
    path.open("xb").close()
    with _connect(path) as connection:
        connection.executescript(_SCHEMA)


def load_sessions(path: str | PathLike[str]) -> list[Session]:
    """Read every session in a database, oldest first.

    Args:
        path: The database file.

    Raises:
        FileNotFoundError: There is no such file.
        DatabaseError: The file is not a Clubrator database, is from an unsupported
            version, or cannot be read.
    """
    path = Path(path)
    with _open(path) as connection:
        sessions = connection.execute(
            "SELECT id, date, sequence, notes FROM sessions ORDER BY date, sequence"
        ).fetchall()
        shots: dict[int, list[Shot]] = {row[0]: [] for row in sessions}
        columns = ", ".join(_SHOT_COLUMNS)
        for session_id, *values in connection.execute(
            f"SELECT session_id, {columns} FROM shots ORDER BY id"
        ):
            shot = dict(zip(_SHOT_COLUMNS, values, strict=True))
            if shot["swing"] is not None:
                shot["swing"] = SwingType(shot["swing"])
            shots[session_id].append(Shot(**shot))
        return [
            Session(
                date=date.fromisoformat(day),
                sequence=sequence,
                shots=tuple(shots[session_id]),
                notes=notes,
            )
            for session_id, day, sequence, notes in sessions
        ]


def save_sessions(path: str | PathLike[str], sessions: Iterable[Session]) -> None:
    """Add sessions to a database, replacing any with the same date and sequence.

    Other sessions in the database are kept. If anything fails, nothing is changed.

    Args:
        path: The database file, which must exist.
        sessions: The sessions to add.

    Raises:
        FileNotFoundError: There is no such file.
        DatabaseError: The file is not a Clubrator database, is from an unsupported
            version, or cannot be changed.
    """
    path = Path(path)
    columns = ", ".join(_SHOT_COLUMNS)
    marks = ", ".join("?" for _ in _SHOT_COLUMNS)
    with _open(path) as connection:
        for session in sessions:
            key = (session.date.isoformat(), session.sequence)
            connection.execute(
                "DELETE FROM sessions WHERE date = ? AND sequence = ?", key
            )
            session_id = connection.execute(
                "INSERT INTO sessions (date, sequence, notes) VALUES (?, ?, ?)",
                (*key, session.notes),
            ).lastrowid
            connection.executemany(
                f"INSERT INTO shots (session_id, {columns}) VALUES (?, {marks})",
                (
                    (session_id, *(getattr(shot, name) for name in _SHOT_COLUMNS))
                    for shot in session.shots
                ),
            )


@contextmanager
def _open(path: Path) -> Iterator[sqlite3.Connection]:
    """Connect to an existing database, after checking that it is one of ours.

    Args:
        path: The database file.

    Raises:
        FileNotFoundError: There is no such file.
        DatabaseError: The file is not a Clubrator database, is from an unsupported
            version, or cannot be used.
    """
    if not path.exists():
        raise FileNotFoundError(f"{path}: no such database")
    with _connect(path) as connection:
        (application_id,) = connection.execute("PRAGMA application_id").fetchone()
        if application_id != _APPLICATION_ID:
            raise DatabaseError(f"{path}: not a Clubrator database")
        (version,) = connection.execute("PRAGMA user_version").fetchone()
        if version != _SCHEMA_VERSION:
            raise DatabaseError(
                f"{path}: database version {version} is not supported, "
                f"expected {_SCHEMA_VERSION}"
            )
        yield connection


@contextmanager
def _connect(path: Path) -> Iterator[sqlite3.Connection]:
    """Commit on success, roll back on failure, and always close.

    The mode stops SQLite from creating a missing file.

    Args:
        path: The database file, which is not checked.

    Raises:
        DatabaseError: SQLite reports an error, or a ValueError is raised while the
            connection is in use.
    """
    try:
        uri = f"{path.resolve().as_uri()}?mode=rw"
        with closing(sqlite3.connect(uri, uri=True)) as connection, connection:
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
    except (sqlite3.Error, ValueError) as error:
        raise DatabaseError(f"{path}: {error}") from error
