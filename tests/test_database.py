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
    read_sessions,
    save_sessions,
)

FIXTURES = Path(__file__).parent / "fixtures"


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
    save_sessions(database, reversed(sessions))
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
    save_sessions(database, [session])
    assert load_sessions(database) == [session]


def test_saving_again_replaces_only_that_session(
    database: Path, sessions: list[Session]
) -> None:
    save_sessions(database, sessions)
    shorter = replace(sessions[0], shots=sessions[0].shots[:2], notes="edited")
    save_sessions(database, [shorter])
    assert load_sessions(database) == [shorter, sessions[1]]
    with closing(sqlite3.connect(database)) as connection:
        (count,) = connection.execute("SELECT count(*) FROM shots").fetchone()
    assert count == 2 + len(sessions[1].shots)


def test_failed_save_changes_nothing(database: Path, sessions: list[Session]) -> None:
    save_sessions(database, sessions)
    edited = replace(sessions[0], notes="edited")
    broken_shot = replace(sessions[1].shots[0], club=None)  # type: ignore[arg-type]
    broken = replace(sessions[1], shots=(broken_shot,))
    with pytest.raises(DatabaseError, match="NOT NULL"):
        save_sessions(database, [edited, broken])
    assert load_sessions(database) == sessions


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
        ("PRAGMA user_version = 2", "version 2 is not supported, expected 1"),
        ("UPDATE shots SET swing = 'huge'", "'huge' is not a valid SwingType"),
    ],
)
def test_unsupported_content_is_rejected(
    database: Path, sessions: list[Session], statement: str, message: str
) -> None:
    save_sessions(database, sessions)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(statement)
    with pytest.raises(DatabaseError, match=message):
        load_sessions(database)


def test_folder_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(DatabaseError, match="unable to open"):
        load_sessions(tmp_path)
