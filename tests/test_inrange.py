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

from datetime import date
from pathlib import Path

import pytest

from clubrator import InrangeFormatError, read_session, read_sessions

FIXTURES = Path(__file__).parent / "fixtures"
FIRST = FIXTURES / "shot_data 20260105.csv"


def write_export(folder: Path, name: str, old: str = "", new: str = "") -> Path:
    """Copy the first fixture under a new name, replacing old with new once."""
    text = FIRST.read_text(encoding="utf-8")
    assert old in text
    path = folder / name
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return path


def test_reads_every_kind_of_value() -> None:
    session = read_session(FIRST)
    shot = session.shots[1]

    assert session.date == date(2026, 1, 5)
    assert len(session.shots) == 5
    assert (shot.number, shot.club) == (2, "7i")
    assert shot.carry_range_m == 45
    assert shot.flat_carry_range_m == 30
    assert shot.carry_premium_m == 46
    assert shot.flat_carry_premium_m == 31
    assert shot.total_range_m == 57
    assert shot.flat_total_range_m == 42
    assert shot.total_premium_m == 58
    assert shot.flat_total_premium_m == 43
    assert (shot.apex_range_m, shot.apex_premium_m) == (3, 3)
    assert (shot.ball_speed_range_kph, shot.ball_speed_premium_kph) == (100, 102)
    assert (shot.launch_angle_range_deg, shot.launch_angle_premium_deg) == (11, 12)
    assert shot.strokes_gained_raw is None


def test_curve_is_negative_left_and_positive_right() -> None:
    curves = [shot.curve for shot in read_session(FIRST).shots]
    assert curves == [0, -1, 2, 0, -3]


def test_missing_distance_is_none() -> None:
    shot = read_session(FIXTURES / "shot_data 20260112.csv").shots[2]
    assert shot.flat_carry_range_m is None


def test_folder_is_read_in_date_and_sequence_order(tmp_path: Path) -> None:
    for name in ("a 20260202-10.csv", "a 20260202-2.csv", "z 20260202.csv"):
        write_export(tmp_path, name)
    write_export(tmp_path, "z 20260101.CSV")
    (tmp_path / "._a 20260202.csv").write_bytes(b"\x00\xff")
    (tmp_path / "notes.txt").write_text("ignored")

    sessions = read_sessions(tmp_path)

    assert [(s.date.month, s.sequence) for s in sessions] == [
        (1, 1),
        (2, 1),
        (2, 2),
        (2, 10),
    ]


def test_unparsed_columns_keep_their_text(tmp_path: Path) -> None:
    path = write_export(tmp_path, "a 20260101.csv", "7i,--", "7i,+0.3")
    assert read_session(path).shots[0].strokes_gained_raw == "+0.3"


@pytest.mark.parametrize(
    "name", ["shot_data.csv", "shot_data 20261332.csv", "shot_data 20260101 (1).csv"]
)
def test_filename_without_a_usable_date_is_rejected(tmp_path: Path, name: str) -> None:
    with pytest.raises(InrangeFormatError, match="must end with a date"):
        read_session(write_export(tmp_path, name))


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("Apex (m),", "Apex (yd),", r"missing columns: Apex \(m\)"),
        ("9°", "nine", "line 2: unexpected value 'nine' for 'Launch Angle"),
        ("25.0", "nan", "line 2: unexpected value 'nan'"),
        (",1L,", ",1X,", "line 3: unexpected value '1X' for 'Curve'"),
        (",1L,", ",1,", "line 3: unexpected value '1' for 'Curve'"),
        ("1,7i,--,", "1,7i,", "line 2: wrong number of values"),
        ("1,7i,--,", "1,7i,--,--,", "line 2: wrong number of values"),
    ],
)
def test_unexpected_content_is_rejected(
    tmp_path: Path, old: str, new: str, message: str
) -> None:
    path = write_export(tmp_path, "a 20260101.csv", old, new)
    with pytest.raises(InrangeFormatError, match=message):
        read_session(path)


def test_unknown_column_is_reported(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = write_export(tmp_path, "a 20260101.csv")
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([lines[0] + ",New", lines[1] + ",x"]), encoding="utf-8")

    assert len(read_session(path).shots) == 1
    assert "ignoring unknown columns: ['New']" in caplog.text


def test_empty_folder_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(InrangeFormatError, match="no .csv files found"):
        read_sessions(tmp_path)
