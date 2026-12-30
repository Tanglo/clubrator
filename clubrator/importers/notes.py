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

"""Reader for the notes file a player can keep next to each session."""

import configparser
import re
from dataclasses import dataclass, field, replace
from importlib.resources import files
from pathlib import Path

from clubrator.core.models import Session

# Some editors turn a typed hyphen into a longer dash, so accept those too.
_BLOCK = re.compile(r"(\d+)(?:\s*[-\u2013\u2014]\s*(\d+|end))?")
# "#" is left out so that a comment after a swing type is not taken as part of it.
_SWING = re.compile(r"[^\W_][\w '/.%+-]*")
_LONGEST_SWING = 20  # the report has to fit it in a table heading
_RESERVED = "not recorded"


class NotesFormatError(ValueError):
    """A notes file does not match the template."""


@dataclass(frozen=True, slots=True)
class SessionNotes:
    """Free text, and the swing type for each shot number that was listed."""

    text: str | None = None
    """The free text, or None without any."""
    swings: dict[int, str] = field(default_factory=dict)
    """Swing types by shot number. Shots that were not listed are left out."""


def find_notes(export: Path) -> Path | None:
    """The notes file beside an export, which has the same name ending in .txt.

    Args:
        export: The export, whose notes file may not exist.
    """
    path = export.with_suffix(".txt")
    return path if path.is_file() else None


def create_notes(export: Path) -> Path:
    """Put a blank notes file beside an export, and return its path.

    Args:
        export: The export, which is not checked.

    Raises:
        FileExistsError: There is already a notes file. It is left as it is.
        OSError: The file cannot be created.
    """
    template = files("clubrator") / "templates" / "session notes template.txt"
    path = export.with_suffix(".txt")
    with path.open("x", encoding="utf-8") as file:
        file.write(template.read_text(encoding="utf-8"))
    return path


def copy_notes(source: Session, target: Session) -> Session:
    """Give a session the notes of another, matching swing types by shot number.

    Args:
        source: The session with the notes.
        target: The session to give them to. It is not changed; a copy is returned.
    """
    swings = {shot.number: shot.swing for shot in source.shots}
    shots = tuple(replace(s, swing=swings.get(s.number)) for s in target.shots)
    return replace(target, shots=shots, notes=source.notes)


def read_notes(path: Path, last_shot: int) -> SessionNotes:
    """Read the notes file for a session.

    Args:
        path: The notes file.
        last_shot: The highest shot number in the session. "end" in the file means this
            shot, and no shot can be beyond it.

    Raises:
        NotesFormatError: The file does not match the template, or lists a shot twice or
            one that is not in the session.
        OSError: The file cannot be read.
    """
    parser = configparser.ConfigParser(
        delimiters=("=",), comment_prefixes=("#",), interpolation=None
    )
    try:
        parser.read_string(path.read_text(encoding="utf-8-sig"), source=path.name)
        _check_names(parser)
        swings = _parse_swings(dict(parser["swings"]), last_shot)
    except (configparser.Error, ValueError) as error:
        message = " ".join(str(error).split())
        raise NotesFormatError(f"{path.name}: {message}") from error
    return SessionNotes(
        text=parser.get("session", "notes", fallback="") or None, swings=swings
    )


def _check_names(parser: configparser.ConfigParser) -> None:
    unknown = set(parser.sections()) - {"session", "swings"}
    if unknown:
        raise ValueError(f"unknown section [{min(unknown)}]")
    if "swings" not in parser:
        raise ValueError("the [swings] section is missing")
    if "session" in parser:
        unknown = set(parser["session"]) - {"notes"}
        if unknown:
            raise ValueError(f"unknown name {min(unknown)!r} in [session]")


def _parse_swings(blocks: dict[str, str], last_shot: int) -> dict[int, str]:
    swings: dict[int, str] = {}
    block_of: dict[int, str] = {}
    for block, name in blocks.items():
        swing = _parse_swing(name, block)
        for shot in _parse_block(block, last_shot):
            if shot in swings:
                raise ValueError(
                    f"shot {shot} is in both {block_of[shot]!r} and {block!r}"
                )
            swings[shot] = swing
            block_of[shot] = block
    return swings


def _parse_swing(name: str, block: str) -> str:
    """Tidy a swing type, so that "Half  punch" is the same as "half punch".

    Args:
        name: The swing type as typed.
        block: The shots it is for, to name in an error.

    Raises:
        ValueError: The name cannot be used.
    """
    swing = " ".join(name.lower().split())
    if not swing:
        raise ValueError(f"no swing type for shots {block!r}")
    if swing == _RESERVED:
        raise ValueError(
            f"{_RESERVED!r} cannot be a swing type, so leave out shots {block!r}"
        )
    if len(swing) > _LONGEST_SWING:
        raise ValueError(
            f"swing type {swing!r} is longer than {_LONGEST_SWING} characters"
        )
    if _SWING.fullmatch(swing) is None:
        raise ValueError(
            f"swing type {swing!r} must start with a letter or number, and can only "
            "have letters, numbers, spaces and _ ' / . % + -"
        )
    return swing


def _parse_block(block: str, last_shot: int) -> range:
    match = _BLOCK.fullmatch(block)
    if match is None:
        raise ValueError(f"{block!r} is not a shot number or a range such as '1-40'")
    first = int(match[1])
    last = last_shot if match[2] == "end" else int(match[2] or first)
    if not 1 <= first <= last <= last_shot:
        raise ValueError(f"shots {block!r} are not within 1-{last_shot}")
    return range(first, last + 1)
