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

import shutil
from pathlib import Path

import pytest

from clubrator import NotesFormatError, read_session, read_sessions
from clubrator.importers.notes import create_notes, read_notes

FIXTURES = Path(__file__).parent / "fixtures"
QUARTER, HALF, FULL = "quarter", "half", "full"


def write_notes(folder: Path, text: str) -> Path:
    path = folder / "a 20260101.txt"
    path.write_text(text, encoding="utf-8")
    return path


def test_notes_are_applied_to_the_session() -> None:
    session = read_session(FIXTURES / "shot_data 20260112.csv")
    assert [shot.swing for shot in session.shots] == [QUARTER, HALF, None, FULL]
    assert session.notes == "Ground floor, 50% effort = easy"


def test_no_swing_is_recorded_without_a_notes_file() -> None:
    session = read_session(FIXTURES / "shot_data 20260105.csv")
    assert {shot.swing for shot in session.shots} == {None}
    assert session.notes is None


@pytest.mark.parametrize("block", ["2-4", "2 - 4", "2-end", "2-END", "2\u20134"])
def test_ways_to_write_a_block(tmp_path: Path, block: str) -> None:
    path = write_notes(tmp_path, f"[swings]\n{block} = Half\n")
    assert read_notes(path, last_shot=4).swings == {2: HALF, 3: HALF, 4: HALF}


@pytest.mark.parametrize(
    ("typed", "swing"),
    [
        ("Half   PUNCH", "half punch"),
        ("3/4", "3/4"),
        ("knock-down", "knock-down"),
        ("50%", "50%"),
        ("a" * 20, "a" * 20),
    ],
)
def test_any_name_can_be_a_swing_type(tmp_path: Path, typed: str, swing: str) -> None:
    path = write_notes(tmp_path, f"[swings]\n1 = {typed}\n")
    assert read_notes(path, last_shot=1).swings == {1: swing}


def test_blank_notes_record_no_swings(tmp_path: Path) -> None:
    path = create_notes(tmp_path / "a 20260101.csv")
    assert path == tmp_path / "a 20260101.txt"
    notes = read_notes(path, last_shot=9)
    assert notes.text is None
    assert notes.swings == {}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("[swings]\n1-3 = half\n3-end = full", "shot 3 is in both '1-3' and '3-end'"),
        ("[swings]\n1-3 =", "no swing type for shots '1-3'"),
        ("[swings]\n1-3 = Not Recorded", "'not recorded' cannot be a swing type"),
        ("[swings]\n1-3 = half # easy", "'half # easy' must start with a letter"),
        ("[swings]\n1-3 = -", "'-' must start with a letter"),
        ("[swings]\n1-3 = " + "a" * 21, "is longer than 20 characters"),
        ("[swings]\n1-6 = half", "shots '1-6' are not within 1-5"),
        ("[swings]\n0-2 = half", "not within 1-5"),
        ("[swings]\n3-2 = half", "not within 1-5"),
        ("[swings]\nfirst-2 = half", "'first-2' is not a shot number"),
        ("[swings]\n1 = half\n1 = full", "already exists"),
        ("[swings]\n1-3 half", "parsing errors"),
        ("[session]\nnotes = x", r"the \[swings\] section is missing"),
        ("[session]\nnote = x\n[swings]", "unknown name 'note'"),
        ("[swing]\n1 = half\n[swings]", r"unknown section \[swing\]"),
    ],
)
def test_mistakes_are_rejected(tmp_path: Path, text: str, message: str) -> None:
    path = write_notes(tmp_path, text)
    with pytest.raises(NotesFormatError, match=f"^a 20260101.txt: .*{message}"):
        read_notes(path, last_shot=5)


def test_notes_without_a_matching_export_are_reported(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    shutil.copy(FIXTURES / "shot_data 20260105.csv", tmp_path)
    write_notes(tmp_path, "[swings]\n")
    read_sessions(tmp_path)
    assert "a 20260101.txt: ignored, no .csv has the same name" in caplog.text
