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

import sqlite3
from contextlib import closing
from dataclasses import fields, replace
from pathlib import Path

import pytest

from clubrator import (
    DatabaseError,
    Session,
    Shot,
    create_database,
    load_sessions,
    load_swing_types,
    read_sessions,
    remove_sessions,
    save_sessions,
)

FIXTURES = Path(__file__).parent / "fixtures"
SWINGS = ["full", "half", "quarter"]


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    create_database(path)
    return path


@pytest.fixture
def sessions() -> list[Session]:
    return read_sessions(FIXTURES)


def test_new_database_is_blank(database: Path) -> None:
    assert load_sessions(database) == []


def test_sessions_come_back_the_same_and_in_order(
    database: Path, sessions: list[Session]
) -> None:
    save_sessions(database, reversed(sessions), SWINGS)
    assert load_sessions(database) == sessions


def test_every_shot_field_has_its_own_column(
    database: Path, sessions: list[Session]
) -> None:
    shot = sessions[1].shots[0]
    assert shot.swing is not None
    different = {
        field.name: field.name if field.name.endswith("_raw") else float(index)
        for index, field in enumerate(fields(Shot))
        if field.name not in ("number", "club", "swing")
    }
    shot = Shot(number=7, club="PW", swing=shot.swing, **different)  # type: ignore[arg-type]
    session = replace(sessions[1], shots=(shot,))
    save_sessions(database, [session], SWINGS)
    assert load_sessions(database) == [session]


def test_saving_again_replaces_only_that_session(
    database: Path, sessions: list[Session]
) -> None:
    save_sessions(database, sessions, SWINGS)
    shorter = replace(sessions[0], shots=sessions[0].shots[:2], notes="edited")
    save_sessions(database, [shorter])
    assert load_sessions(database) == [shorter, sessions[1]]
    with closing(sqlite3.connect(database)) as connection:
        (count,) = connection.execute("SELECT count(*) FROM shots").fetchone()
    assert count == 2 + len(sessions[1].shots)


def test_failed_save_changes_nothing(database: Path, sessions: list[Session]) -> None:
    save_sessions(database, sessions, SWINGS)
    edited = replace(sessions[0], notes="edited")
    broken_shot = replace(sessions[1].shots[0], club=None)  # type: ignore[arg-type]
    broken = replace(sessions[1], shots=(broken_shot,))
    with pytest.raises(DatabaseError, match="NOT NULL"):
        save_sessions(database, [edited, broken])
    assert load_sessions(database) == sessions


def test_removing_a_session_leaves_the_others(
    database: Path, sessions: list[Session]
) -> None:
    save_sessions(database, sessions, SWINGS)
    second = replace(sessions[1], sequence=2)
    save_sessions(database, [second])
    remove_sessions(database, [sessions[1]])
    assert load_sessions(database) == [sessions[0], second]
    assert load_swing_types(database) == SWINGS
    with closing(sqlite3.connect(database)) as connection:
        (count,) = connection.execute("SELECT count(*) FROM shots").fetchone()
    assert count == len(sessions[0].shots) + len(second.shots)


def test_swing_types_keep_the_order_they_were_added(database: Path) -> None:
    assert load_swing_types(database) == []
    save_sessions(database, [], ["punch", "half"])
    save_sessions(database, [], ["half", "chip"])
    assert load_swing_types(database) == ["punch", "half", "chip"]


def test_unknown_swing_type_is_not_stored(
    database: Path, sessions: list[Session]
) -> None:
    with pytest.raises(DatabaseError, match="unknown swing type 'half'"):
        save_sessions(database, sessions, ["quarter", "full"])
    assert load_sessions(database) == []
    assert load_swing_types(database) == []


def test_existing_file_is_never_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "test.db"
    path.write_text("precious")
    with pytest.raises(FileExistsError):
        create_database(path)
    assert path.read_text() == "precious"


def test_missing_database_is_not_created(tmp_path: Path) -> None:
    path = tmp_path / "gone.db"
    with pytest.raises(FileNotFoundError):
        load_sessions(path)
    assert not path.exists()


@pytest.mark.parametrize(
    ("statement", "message"),
    [
        ("PRAGMA application_id = 0", "not a Clubrator database"),
        ("PRAGMA user_version = 3", "version 3 is not supported, expected 2$"),
        ("PRAGMA user_version = 1", "from an older Clubrator. Move or rename it"),
    ],
)
def test_unsupported_content_is_rejected(
    database: Path, sessions: list[Session], statement: str, message: str
) -> None:
    save_sessions(database, sessions, SWINGS)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(statement)
    with pytest.raises(DatabaseError, match=message):
        load_sessions(database)


def test_folder_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(DatabaseError, match="unable to open"):
        load_sessions(tmp_path)
