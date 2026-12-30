# Clubrator: analyses shot data exported from the Inrange golf app.
# Copyright (C) 2026 Lee Walsh
#
# This program is free software: you can redistribute it and/or modify it under the
# terms of the GNU General Public License as published by the Free Software Foundation,
# either version 3 of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT ANY
# WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A
# PARTICULAR PURPOSE. See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along with this
# program. If not, see <https://www.gnu.org/licenses/>.

"""Keeps sessions in a SQLite database file."""

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
from dataclasses import fields
from datetime import date
from os import PathLike
from pathlib import Path

from clubrator.core.models import Session, Shot

# Marks the file as Clubrator's, so other SQLite files are not changed by mistake.
_APPLICATION_ID = 0x436C7562  # "Club"
# Raise this whenever _SCHEMA changes, including when Shot gains a field.
_SCHEMA_VERSION = 2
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
CREATE TABLE swing_types (
    position INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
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
    swing TEXT REFERENCES swing_types (name) ON UPDATE CASCADE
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


def load_swing_types(path: str | PathLike[str]) -> list[str]:
    """Read the swing types in a database, in the order they were added.

    Args:
        path: The database file.

    Raises:
        FileNotFoundError: There is no such file.
        DatabaseError: The file is not a Clubrator database, is from an unsupported
            version, or cannot be read.
    """
    with _open(Path(path)) as connection:
        rows = connection.execute("SELECT name FROM swing_types ORDER BY position")
        return [name for (name,) in rows]


def save_sessions(
    path: str | PathLike[str],
    sessions: Iterable[Session],
    new_swing_types: Iterable[str] = (),
) -> None:
    """Add sessions to a database, replacing any with the same date and sequence.

    Other sessions in the database are kept. If anything fails, nothing is changed.
    Swing types have to be added on purpose, so that a typing mistake is not stored as
    a new one.

    Args:
        path: The database file, which must exist.
        sessions: The sessions to add.
        new_swing_types: Swing types to add first, in order. Any that the database
            already has are left as they are.

    Raises:
        FileNotFoundError: There is no such file.
        DatabaseError: The file is not a Clubrator database, is from an unsupported
            version, or cannot be changed, or a session has a swing type that is
            neither in the database nor among the new ones.
    """
    path = Path(path)
    columns = ", ".join(_SHOT_COLUMNS)
    marks = ", ".join("?" for _ in _SHOT_COLUMNS)
    with _open(path) as connection:
        connection.executemany(
            "INSERT OR IGNORE INTO swing_types (name) VALUES (?)",
            ((name,) for name in new_swing_types),
        )
        known = {name for (name,) in connection.execute("SELECT name FROM swing_types")}
        for session in sessions:
            for shot in session.shots:
                if shot.swing is not None and shot.swing not in known:
                    raise DatabaseError(f"{path}: unknown swing type {shot.swing!r}")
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


def remove_sessions(path: str | PathLike[str], sessions: Iterable[Session]) -> None:
    """Remove sessions from a database, with their shots and notes.

    Swing types are kept, even if no other session uses them. If anything fails, nothing
    is changed.

    Args:
        path: The database file, which must exist.
        sessions: The sessions to remove, which are found by date and sequence. Any that
            are not in the database are ignored.

    Raises:
        FileNotFoundError: There is no such file.
        DatabaseError: The file is not a Clubrator database, is from an unsupported
            version, or cannot be changed.
    """
    with _open(Path(path)) as connection:
        connection.executemany(
            "DELETE FROM sessions WHERE date = ? AND sequence = ?",
            ((s.date.isoformat(), s.sequence) for s in sessions),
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
            message = (
                f"{path}: database version {version} is not supported, "
                f"expected {_SCHEMA_VERSION}"
            )
            if version < _SCHEMA_VERSION:
                message += (
                    ". It is from an older Clubrator. Move or rename it, then import "
                    "your sessions into a new database"
                )
            raise DatabaseError(message)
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
