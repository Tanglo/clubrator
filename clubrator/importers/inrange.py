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

"""Reader for the CSV files exported by the Inrange app."""

import csv
import logging
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import date, datetime
from os import PathLike
from pathlib import Path

from clubrator.core.models import Session, Shot
from clubrator.importers.notes import SessionNotes, find_notes, read_notes

logger = logging.getLogger(__name__)

_MISSING = "--"
_COLUMNS = (
    "Shot #",
    "Club",
    "Strokes Gained",
    "Carry Dist. Range (m)",
    "Flat Carry Dist. Range (m)",
    "Carry Dist. Premium (m)",
    "Flat Carry Dist. Premium (m)",
    "Total Dist. Range (m)",
    "Flat Total Dist. Range (m)",
    "Total Dist. Premium (m)",
    "Flat Total Dist. Premium (m)",
    "Apex (m)",
    "Apex (m) Premium",
    "Ball Speed (kph)",
    "Ball Speed (kph) Premium",
    "Launch Direction",
    "Launch Angle (deg)",
    "Launch Angle (deg) Premium",
    "From Centre (m)",
    "Curve",
    "Prox to Hole (m)",
    "Target (m)",
)
_FILENAME_DATE = re.compile(r"(?<!\d)(\d{8})(?:-(\d{1,2}))?$")
_CURVE = re.compile(r"(\d+(?:\.\d+)?)([LR]?)")


class InrangeFormatError(ValueError):
    """A file does not match the expected Inrange export format."""


def read_sessions(path: str | PathLike[str]) -> list[Session]:
    """Read one export, or every export directly inside a folder, oldest first.

    Args:
        path: The export, or the folder.

    Raises:
        InrangeFormatError: An export is not in the expected format, or the folder has
            no .csv files.
        NotesFormatError: A notes file does not match the template.
        OSError: A file or the folder cannot be read.
    """
    sessions = (read_session(file) for file in find_exports(path))
    return sorted(sessions, key=lambda s: (s.date, s.sequence))


def find_exports(path: str | PathLike[str]) -> list[Path]:
    """The file given, or every export directly inside the folder given.

    Args:
        path: The file, which is not checked, or the folder.

    Raises:
        InrangeFormatError: The folder has no .csv files.
        OSError: The folder cannot be read.
    """
    path = Path(path)
    if not path.is_dir():
        return [path]

    files = sorted(
        file
        for file in path.iterdir()
        if file.suffix.lower() == ".csv" and not file.name.startswith(".")
    )
    if not files:
        raise InrangeFormatError(f"{path}: no .csv files found")
    _warn_about_unmatched_notes(path, files)
    return files


def read_session(path: str | PathLike[str]) -> Session:
    """Read one export, with its notes file if there is one beside it.

    The session date comes from the end of the filename. The notes file has the same
    name, ending in .txt.

    Args:
        path: The export.

    Raises:
        InrangeFormatError: The filename does not end with a date, or the contents are
            not in the expected format.
        NotesFormatError: The notes file does not match the template.
        OSError: The export or its notes file cannot be read.
    """
    path = Path(path)
    session_date, sequence = _parse_filename(path)
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, strict=True)
            _check_columns(path, reader.fieldnames or ())
            shots = []
            for row in reader:
                try:
                    shots.append(_parse_shot(row))
                except ValueError as error:
                    raise InrangeFormatError(
                        f"{path.name}, line {reader.line_num}: {error}"
                    ) from error
    except (csv.Error, UnicodeDecodeError) as error:
        raise InrangeFormatError(f"{path.name}: not a readable CSV: {error}") from error

    notes = SessionNotes()
    notes_path = find_notes(path)
    if notes_path is not None:
        last_shot = max((shot.number for shot in shots), default=0)
        notes = read_notes(notes_path, last_shot)
    return Session(
        date=session_date,
        sequence=sequence,
        shots=tuple(
            replace(shot, swing=notes.swings.get(shot.number)) for shot in shots
        ),
        notes=notes.text,
    )


def _warn_about_unmatched_notes(folder: Path, exports: Sequence[Path]) -> None:
    stems = {file.stem for file in exports}
    for file in sorted(folder.iterdir()):
        if (
            file.suffix.lower() == ".txt"
            and not file.name.startswith(".")
            and file.stem not in stems
        ):
            logger.warning("%s: ignored, no .csv has the same name", file.name)


def _parse_filename(path: Path) -> tuple[date, int]:
    match = _FILENAME_DATE.search(path.stem)
    if match:
        try:
            session_date = datetime.strptime(match[1], "%Y%m%d").date()
        except ValueError:
            pass
        else:
            return session_date, int(match[2] or 1)
    raise InrangeFormatError(
        f"{path.name}: the filename must end with a date, "
        "such as 'shot_data 20261221.csv' or 'shot_data 20261221-2.csv'"
    )


def _check_columns(path: Path, names: Sequence[str]) -> None:
    missing = [name for name in _COLUMNS if name not in names]
    if missing:
        raise InrangeFormatError(
            f"{path.name}: missing columns: {', '.join(missing)}. "
            "Only exports in metres and km/h are supported."
        )
    unknown = [name for name in names if name not in _COLUMNS]
    if unknown:
        logger.warning("%s: ignoring unknown columns: %s", path.name, unknown)


def _parse_shot(row: Mapping[str, str | None]) -> Shot:
    if None in row or None in row.values():
        raise ValueError("wrong number of values")

    def text(column: str) -> str | None:
        value = (row[column] or "").strip()
        return None if value in ("", _MISSING) else value

    def number(column: str, suffix: str = "") -> float | None:
        value = text(column)
        if value is None:
            return None
        try:
            parsed = float(value.removesuffix(suffix))
        except ValueError:
            parsed = math.nan
        if not math.isfinite(parsed):
            raise ValueError(f"unexpected value {value!r} for {column!r}")
        return parsed

    shot_number = text("Shot #")
    club = text("Club")
    if shot_number is None or not shot_number.isdecimal():
        raise ValueError(f"unexpected value {row['Shot #']!r} for 'Shot #'")

    return Shot(
        number=int(shot_number),
        club=club or "Unknown",
        carry_range_m=number("Carry Dist. Range (m)"),
        flat_carry_range_m=number("Flat Carry Dist. Range (m)"),
        carry_premium_m=number("Carry Dist. Premium (m)"),
        flat_carry_premium_m=number("Flat Carry Dist. Premium (m)"),
        total_range_m=number("Total Dist. Range (m)"),
        flat_total_range_m=number("Flat Total Dist. Range (m)"),
        total_premium_m=number("Total Dist. Premium (m)"),
        flat_total_premium_m=number("Flat Total Dist. Premium (m)"),
        apex_range_m=number("Apex (m)"),
        apex_premium_m=number("Apex (m) Premium"),
        ball_speed_range_kph=number("Ball Speed (kph)"),
        ball_speed_premium_kph=number("Ball Speed (kph) Premium"),
        launch_angle_range_deg=number("Launch Angle (deg)", "°"),
        launch_angle_premium_deg=number("Launch Angle (deg) Premium", "°"),
        curve=_parse_curve(text("Curve")),
        strokes_gained_raw=text("Strokes Gained"),
        launch_direction_raw=text("Launch Direction"),
        from_centre_raw=text("From Centre (m)"),
        proximity_to_hole_raw=text("Prox to Hole (m)"),
        target_raw=text("Target (m)"),
    )


def _parse_curve(value: str | None) -> float | None:
    if value is None:
        return None
    match = _CURVE.fullmatch(value)
    if match is None or (not match[2] and float(match[1]) != 0):
        raise ValueError(f"unexpected value {value!r} for 'Curve'")
    size = float(match[1])
    return -size if match[2] == "L" else size
