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

"""The `clubrator` command, and what the user types and sees."""

import argparse
import math
import re
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from difflib import get_close_matches
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from clubrator.core.models import DistanceMetric, Session, Shot
from clubrator.core.summary import ClubSummary, all_swing_types, summarise_by_club
from clubrator.importers.inrange import InrangeFormatError, find_exports, read_session
from clubrator.importers.notes import (
    NotesFormatError,
    copy_notes,
    create_notes,
    find_notes,
)
from clubrator.storage.database import (
    DatabaseError,
    create_database,
    load_sessions,
    load_swing_types,
    remove_sessions,
    save_sessions,
)

NO_SESSIONS = "No sessions stored yet. Add some with: clubrator import PATH"
_LONGEST_LABEL = 200
_SIMILAR = 0.75  # enough to match "hlaf" with "half"
NOTES_KEPT = "   (no notes file, so the stored notes are kept)"


@dataclass(frozen=True, slots=True)
class _Choice:
    """The sessions from one date and sequence to another, as typed by the user."""

    text: str
    first: tuple[date, float]
    last: tuple[date, float]

    def includes(self, session: Session) -> bool:
        return self.first <= (session.date, session.sequence) <= self.last


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line tool.

    Problems with a database, export, notes file or other file are printed as errors,
    not raised.

    Args:
        argv: The arguments, without the program name. None uses those the program was
            started with.

    Returns:
        The exit status: 0 for success, or 1 if anything went wrong.

    Raises:
        SystemExit: The arguments are not valid, or help was asked for.
    """
    args = _build_parser().parse_args(argv)
    if "database" in args and args.database is None:
        args.database = _default_database()
    run: Callable[[argparse.Namespace], int] = args.run
    try:
        return run(args)
    except (DatabaseError, InrangeFormatError, NotesFormatError, OSError) as error:
        print(f"clubrator: error: {error}", file=sys.stderr)
        return 1


def _notes(args: argparse.Namespace) -> int:
    export: Path = args.export
    if find_notes(export) is not None:
        print(
            f"clubrator: error: {export.with_suffix('.txt')} already exists",
            file=sys.stderr,
        )
        return 1
    # Reading it finds a missing date, before the notes are given the same name.
    read_session(export)
    print(f"Created {create_notes(export)}")
    print("Fill it in with a text editor, then import the session.")
    return 0


def _import(args: argparse.Namespace) -> int:
    imported: dict[tuple[date, int], Session] = {}
    without_notes = set()
    for file in find_exports(args.path):
        session = read_session(file)
        key = (session.date, session.sequence)
        if key in imported:
            raise InrangeFormatError(
                f"{args.path}: more than one file for {_name(session)}. "
                "Number them, such as 'shot_data 20261221-2.csv'"
            )
        imported[key] = session
        if find_notes(file) is None:
            without_notes.add(key)

    if not _database_is_ready(args.database):
        return 1
    stored = {(s.date, s.sequence): s for s in load_sessions(args.database)}
    # A missing notes file is more likely misplaced than meant to remove the notes.
    notes_kept = {k for k in without_notes if k in stored and _has_notes(stored[k])}
    for key in notes_kept:
        imported[key] = copy_notes(stored[key], imported[key])
    imported = dict(sorted(imported.items()))
    changed = {key: s for key, s in imported.items() if stored.get(key) != s}
    replacing = [key for key in changed if key in stored]
    kept = set(replacing)
    if replacing:
        print("Warning: already stored, with different contents:", file=sys.stderr)
        for key in replacing:
            print(
                f"  {_name(stored[key])}\n"
                f"    stored: {_contents(stored[key])}\n"
                f"    new:    {_contents(changed[key])}"
                f"{NOTES_KEPT if key in notes_kept else ''}",
                file=sys.stderr,
            )
        question = "Replace the stored copies, including their notes?"
        if notes_kept.issuperset(replacing):
            question = "Replace the stored copies, but keep their notes?"
        if _confirm(question):
            kept.clear()
    saving = [session for key, session in changed.items() if key not in kept]
    known = load_swing_types(args.database)
    new = [name for name in all_swing_types(_shots(saving), known) if name not in known]
    if new and not _confirm_swing_types(new, known, saving):
        print(
            "clubrator: error: nothing imported. Correct the notes files, then import "
            "again",
            file=sys.stderr,
        )
        return 1
    save_sessions(args.database, saving, new)

    for key, session in imported.items():
        if key not in changed:
            result = "Unchanged"
        elif key in kept:
            result = "Kept"
            session = stored[key]
        elif key in stored:
            result = "Replaced"
        else:
            result = "Added"
        remark = NOTES_KEPT if key in notes_kept and key not in kept else ""
        print(f"{result + ':':<10} {_name(session)}   {_contents(session)}{remark}")
    return 0


def _confirm_swing_types(
    new: Sequence[str], known: Sequence[str], sessions: Sequence[Session]
) -> bool:
    """Ask about swing types not seen before, pointing out any that look like mistakes.

    Args:
        new: The new swing types.
        known: The swing types in the database.
        sessions: The sessions being imported, oldest first.
    """
    shots = Counter(shot.swing for shot in _shots(sessions))
    width = max(len(name) for name in new)
    print("New swing types:", file=sys.stderr)
    # Of two similar new names, the one used less is more likely to be the mistake.
    ranked = sorted(new, key=lambda name: -shots[name])
    for name in new:
        used_in = [s for s in sessions if any(shot.swing == name for shot in s.shots)]
        line = f"  {name:<{width}}   Shots: {shots[name]}   In: {_name(used_in[0])}"
        if len(used_in) > 1:
            line += f" and {len(used_in) - 1} more"
        others = [*known, *ranked[: ranked.index(name)]]
        similar = get_close_matches(name, others, n=1, cutoff=_SIMILAR)
        if similar:
            line += f"   Did you mean {similar[0]!r}?"
        print(line, file=sys.stderr)
    return _confirm("Add them all?" if len(new) > 1 else "Add it?")


def _shots(sessions: Sequence[Session]) -> list[Shot]:
    return [shot for session in sessions for shot in session.shots]


def _sessions(args: argparse.Namespace) -> int:
    if not _database_is_ready(args.database):
        return 1
    sessions = load_sessions(args.database)
    if not args.remove:
        print(_format_sessions(sessions) if sessions else NO_SESSIONS)
        return 0

    chosen = _choose(args.remove, sessions)
    if chosen is None:
        return 1
    print("To be removed:", file=sys.stderr)
    for session in chosen:
        print(f"  {_name(session)}   {_contents(session)}", file=sys.stderr)
    if not _confirm("Remove from the database, including their notes?"):
        print("clubrator: error: nothing removed", file=sys.stderr)
        return 1
    remove_sessions(args.database, chosen)
    print(f"Sessions removed: {len(chosen)}")
    return 0


def _choose(
    choices: Sequence[_Choice], sessions: Sequence[Session]
) -> list[Session] | None:
    """The sessions that match, or None after printing an error if a choice has none.

    Args:
        choices: What the user asked for.
        sessions: Every session stored.
    """
    for choice in choices:
        if not any(choice.includes(s) for s in sessions):
            stored = ", ".join(_name(s) for s in sessions) or "nothing"
            print(
                f"clubrator: error: no session for {choice.text}. Stored: {stored}",
                file=sys.stderr,
            )
            return None
    return [s for s in sessions if any(c.includes(s) for c in choices)]


def _summary(args: argparse.Namespace) -> int:
    if not _database_is_ready(args.database):
        return 1
    sessions = load_sessions(args.database)
    if not sessions:
        print(NO_SESSIONS)
        return 0

    shots = _shots(sessions)
    summaries = summarise_by_club(
        shots, args.metric, args.min_distance, load_swing_types(args.database)
    )
    print(f"Sessions: {len(sessions)}   Shots: {len(shots)}   Metric: {args.metric}")
    print()
    print(_format_table(summaries))

    remarks = _remarks(summaries, args.min_distance)
    if remarks:
        print()
        print("\n".join(remarks))
    return 0


def _report(args: argparse.Namespace) -> int:
    # ReportLab is slow to load, so the other commands should not wait for it.
    from clubrator.report import create_report

    if args.full_report and not (args.session or args.all_sessions):
        print(
            "clubrator: error: --full-report needs --session. "
            "For every session, use --all-sessions",
            file=sys.stderr,
        )
        return 1
    if not _database_is_ready(args.database):
        return 1
    sessions = load_sessions(args.database)
    if not sessions:
        print(f"clubrator: error: {NO_SESSIONS}", file=sys.stderr)
        return 1

    choices: list[_Choice] = args.session or []
    if choices:
        chosen = _choose(choices, sessions)
        if chosen is None:
            return 1
        sessions = chosen

    compare = bool(choices) and len(sessions) > 1
    one_chosen = bool(choices) and len(sessions) == 1
    detailed = sessions if args.all_sessions or args.full_report or one_chosen else []
    if args.scatter_plot and not detailed:
        print(
            "clubrator: error: --scatter-plot needs a single --session, "
            "--full-report or --all-sessions",
            file=sys.stderr,
        )
        return 1

    today = _today()
    compared = title = None
    if compare:
        label, compared = _comparison_labels(choices, sessions)
        name = f"comparison {label}"
    elif one_chosen:
        name = f"report {_file_date(sessions[0].date, sessions[0].sequence)}"
    elif args.all_sessions:
        name = f"report all sessions {_file_date(today, 1)}"
        title = f"Practice report, all sessions, {_title_date(today, 1)}"
    else:
        name = f"report summary {_file_date(today, 1)}"
        title = f"Summary report, {_title_date(today, 1)}"
    output: Path = args.output or Path(f"{name}.pdf")
    if output.exists() and not _confirm(f"{output} already exists. Replace it?"):
        print("clubrator: error: report not written", file=sys.stderr)
        return 1
    output.write_bytes(
        create_report(
            sessions,
            detailed,
            args.metric,
            args.scatter_plot,
            compare,
            compared,
            title,
            load_swing_types(args.database),
        )
    )
    print(f"Report written to {output.absolute()}")
    return 0


def _default_database() -> Path:
    """The same place whichever folder the command is run from."""
    return Path.home() / "Clubrator" / "clubrator.db"


def _database_is_ready(path: Path) -> bool:
    """Offer to create the database if it is missing.

    Only the default folder is created. A missing folder in a path the user typed is
    more likely a mistake.

    Args:
        path: The database file.

    Raises:
        DatabaseError: The new database cannot be set up.
        OSError: The new file, or its folder, cannot be created.
    """
    if path.exists():
        return True
    if not _confirm(f"No database at {path.absolute()}. Create a blank one?"):
        print("clubrator: error: no database to use", file=sys.stderr)
        return False
    if path == _default_database():
        path.parent.mkdir(exist_ok=True)
    create_database(path)
    return True


def _confirm(question: str) -> bool:
    try:
        answer = input(f"{question} [y/N] ")
    except EOFError:  # nobody is there to answer, such as in a script
        print()
        return False
    return answer.strip().lower() in ("y", "yes")


def _contents(session: Session) -> str:
    swings = sum(shot.swing is not None for shot in session.shots)
    return f"Shots: {len(session.shots)}   With swing type: {swings}"


def _has_notes(session: Session) -> bool:
    return bool(session.notes) or any(shot.swing for shot in session.shots)


def _name(session: Session) -> str:
    suffix = f" ({session.sequence})" if session.sequence != 1 else ""
    return f"{session.date}{suffix}"


def _file_date(day: date, sequence: float) -> str:
    """Such as 20261221, or 20261221-2 for a second session that day.

    Args:
        day: The date of the session.
        sequence: Which session of that day it is, from 1.
    """
    return f"{day:%Y%m%d}" + (f"-{sequence}" if sequence != 1 else "")


def _title_date(day: date, sequence: float) -> str:
    """Such as 21 December 2026, or 21 December 2026 (2).

    Args:
        day: The date of the session.
        sequence: Which session of that day it is, from 1.
    """
    return f"{day.day} {day:%B %Y}" + (f" ({sequence})" if sequence != 1 else "")


def _comparison_labels(
    choices: Sequence[_Choice], sessions: Sequence[Session]
) -> tuple[str, str]:
    """What is compared, for the filename and the title of a report.

    These give the dates, ranges and lists chosen, such as "20261201 to 20261214,
    20261221". Filenames are limited to 255 characters, so both give only the ends of a
    long list.

    Args:
        choices: What the user asked for.
        sessions: The sessions that matched, oldest first.
    """
    ordered = sorted(choices, key=lambda choice: (choice.first, choice.last))

    def label(name: Callable[[date, float], str]) -> str:
        return ", ".join(
            dict.fromkeys(
                name(*c.first)
                if c.first == c.last
                else f"{name(c.first[0], 1)} to {name(c.last[0], 1)}"
                for c in ordered
            )
        )

    if len(label(_file_date)) <= _LONGEST_LABEL:
        return label(_file_date), label(_title_date)
    first, last = ((s.date, s.sequence) for s in (sessions[0], sessions[-1]))
    count = f"{len(sessions)} sessions from"
    return (
        f"{count} {_file_date(*first)} to {_file_date(*last)}",
        f"{count} {_title_date(*first)} to {_title_date(*last)}",
    )


def _today() -> date:
    return date.today()


def _remarks(summaries: Sequence[ClubSummary], min_distance: float | None) -> list[str]:
    """Say what the table leaves out.

    Args:
        summaries: The rows of the table.
        min_distance: The shortest distance included, in metres. None includes all.
    """
    remarks = []
    below = sum(s.below_minimum for s in summaries)
    if below:
        remarks.append(f"Shots left out, under {min_distance:g} m: {below}")
    missing = sum(s.missing for s in summaries)
    if missing:
        remarks.append(f"Shots left out, no recorded distance: {missing}")
    return remarks


def _version() -> str:
    try:
        return version("clubrator")
    except PackageNotFoundError:  # run from the source without installing it
        return "(not installed)"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clubrator", description="Analyse shot data from the Inrange golf app."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {_version()}")
    database = argparse.ArgumentParser(add_help=False)
    database.add_argument(
        "--database",
        type=Path,
        metavar="FILE",
        help="the database file to use (default: Clubrator/clubrator.db in your home "
        "folder)",
    )
    metric = argparse.ArgumentParser(add_help=False)
    metric.add_argument(
        "--metric",
        type=DistanceMetric,
        choices=list(DistanceMetric),
        default=DistanceMetric.FLAT_CARRY_RANGE,
        metavar="METRIC",
        help=f"one of: {', '.join(DistanceMetric)} (default: %(default)s)",
    )
    commands = parser.add_subparsers(title="commands", required=True)

    notes = commands.add_parser(
        "notes", help="create a blank notes file beside an Inrange export"
    )
    notes.add_argument("export", type=Path, help="a session .csv")
    notes.set_defaults(run=_notes)

    importer = commands.add_parser(
        "import", parents=[database], help="add Inrange exports to the database"
    )
    importer.add_argument("path", type=Path, help="a session .csv, or a folder of them")
    importer.set_defaults(run=_import)

    sessions = commands.add_parser(
        "sessions", parents=[database], help="list the sessions stored, or remove some"
    )
    sessions.add_argument(
        "--remove",
        type=_session_choice,
        nargs="+",
        action="extend",
        metavar="YYYYMMDD",
        help="remove these from the database: a session, such as 20261221 or "
        "20261221-2, a list, or a range of dates such as 20261201..20261221",
    )
    sessions.set_defaults(run=_sessions)

    summary = commands.add_parser(
        "summary",
        parents=[database, metric],
        help="summarise distance by club and swing",
    )
    summary.set_defaults(run=_summary)
    summary.add_argument(
        "--min-distance",
        type=_distance,
        metavar="METRES",
        help="leave out shots shorter than this, using the chosen metric",
    )

    report = commands.add_parser(
        "report",
        parents=[database, metric],
        help="write a PDF about all sessions combined, or chosen ones",
    )
    selection = report.add_mutually_exclusive_group()
    selection.add_argument(
        "--session",
        type=_session_choice,
        nargs="+",
        action="extend",
        metavar="YYYYMMDD",
        help="report on one session, such as 20261221 or 20261221-2, or compare "
        "several: a list, or a range of dates such as 20261201..20261221",
    )
    selection.add_argument(
        "--all-sessions",
        action="store_true",
        help="add a report on every session, after all of them combined",
    )
    report.add_argument(
        "--full-report",
        action="store_true",
        help="add a report on each session compared (needs --session)",
    )
    report.add_argument(
        "--scatter-plot",
        action="store_true",
        help="add scatter plots to each session's report "
        "(needs a single --session, --full-report or --all-sessions)",
    )
    report.add_argument(
        "--output",
        type=Path,
        metavar="FILE",
        help="where to write the PDF (default: in the current folder, named after "
        "the sessions given, or today's date if none are)",
    )
    report.set_defaults(run=_report)
    return parser


def _session_choice(value: str) -> _Choice:
    dates = re.fullmatch(r"(\d{8})\.\.(\d{8})", value)
    if dates is not None:
        first, last = _date(dates[1]), _date(dates[2])
        if first > last:
            raise argparse.ArgumentTypeError(f"{value} ends before it starts")
        return _Choice(value, (first, 1), (last, math.inf))
    match = re.fullmatch(r"(\d{8})(?:-(\d{1,2}))?", value)
    if match is None:
        raise argparse.ArgumentTypeError(
            f"{value} must look like 20261221, 20261221-2 or 20261201..20261221"
        )
    key = _date(match[1]), int(match[2] or 1)
    return _Choice(value, key, key)


def _date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value} is not a date") from None


def _distance(value: str) -> float:
    distance = float(value)
    if not math.isfinite(distance) or distance < 0:
        raise argparse.ArgumentTypeError("must be zero or more")
    return distance


def _format_sessions(sessions: Sequence[Session]) -> str:
    """A table of sessions, named as --session and --remove expect them.

    Args:
        sessions: The rows, of which there must be at least one.
    """
    names = [_file_date(s.date, s.sequence) for s in sessions]
    width = max(len(name) for name in names)
    lines = [f"{'Session':<{width}}  {'Shots':>5}  {'With swing type':>15}  Notes"]
    for name, s in zip(names, sessions, strict=True):
        swings = sum(shot.swing is not None for shot in s.shots)
        line = f"{name:<{width}}  {len(s.shots):>5}  {swings:>15}  {s.notes or ''}"
        lines.append(line.rstrip())
    return "\n".join(lines)


def _format_table(summaries: Sequence[ClubSummary]) -> str:
    width = max([len("Club"), *(len(s.club) for s in summaries)])
    swings = [s.swing or "not recorded" for s in summaries]
    swing_width = max([len("Swing"), *(len(swing) for swing in swings)])
    lines = [
        f"{'Club':<{width}}  {'Swing':<{swing_width}}  {'Shots':>5}  "
        f"{'Lower 25%':>9}  {'Median':>7}  {'Upper 25%':>9}"
    ]
    for s, swing in zip(summaries, swings, strict=True):
        lines.append(
            f"{s.club:<{width}}  {swing:<{swing_width}}  {s.shots:>5}  "
            f"{_metres(s.lower_quartile):>9}  {_metres(s.median):>7}  "
            f"{_metres(s.upper_quartile):>9}"
        )
    return "\n".join(lines)


def _metres(value: float | None) -> str:
    return "--" if value is None else f"{value:.1f} m"
