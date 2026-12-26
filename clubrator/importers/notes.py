"""Reader for the notes file a player can keep next to each session."""

import configparser
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from clubrator.core.models import Session, SwingType

# Some editors turn a typed hyphen into a longer dash, so accept those too.
_BLOCK = re.compile(r"(\d+)(?:\s*[-\u2013\u2014]\s*(\d+|end))?")


class NotesFormatError(ValueError):
    """A notes file does not match the template."""


@dataclass(frozen=True, slots=True)
class SessionNotes:
    """Free text, and the swing type for each shot number that was listed."""

    text: str | None = None
    """The free text, or None without any."""
    swings: dict[int, SwingType] = field(default_factory=dict)
    """Swing types by shot number. Shots that were not listed are left out."""


def find_notes(export: Path) -> Path | None:
    """The notes file beside an export, which has the same name ending in .txt.

    Args:
        export: The export, whose notes file may not exist.
    """
    path = export.with_suffix(".txt")
    return path if path.is_file() else None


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


def _parse_swings(blocks: dict[str, str], last_shot: int) -> dict[int, SwingType]:
    swings: dict[int, SwingType] = {}
    block_of: dict[int, str] = {}
    for block, name in blocks.items():
        try:
            swing = SwingType(name.lower())
        except ValueError:
            raise ValueError(
                f"unknown swing {name!r} for shots {block!r}, "
                f"use one of: {', '.join(SwingType)}"
            ) from None
        for shot in _parse_block(block, last_shot):
            if shot in swings:
                raise ValueError(
                    f"shot {shot} is in both {block_of[shot]!r} and {block!r}"
                )
            swings[shot] = swing
            block_of[shot] = block
    return swings


def _parse_block(block: str, last_shot: int) -> range:
    match = _BLOCK.fullmatch(block)
    if match is None:
        raise ValueError(f"{block!r} is not a shot number or a range such as '1-40'")
    first = int(match[1])
    last = last_shot if match[2] == "end" else int(match[2] or first)
    if not 1 <= first <= last <= last_shot:
        raise ValueError(f"shots {block!r} are not within 1-{last_shot}")
    return range(first, last + 1)
