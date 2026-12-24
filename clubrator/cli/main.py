import argparse
import math
import re
import sys
from collections.abc import Callable, Sequence
from datetime import date, datetime
from pathlib import Path

from clubrator.core.models import DistanceMetric, Session
from clubrator.core.summary import ClubSummary, summarise_by_club
from clubrator.importers.inrange import InrangeFormatError, read_sessions
from clubrator.importers.notes import NotesFormatError
from clubrator.storage.database import (
    DatabaseError,
    create_database,
    load_sessions,
    save_sessions,
)

DEFAULT_DATABASE = Path("clubrator.db")
NO_SESSIONS = "No sessions stored yet. Add some with: clubrator import PATH"


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    run: Callable[[argparse.Namespace], int] = args.run
    try:
        return run(args)
    except (DatabaseError, InrangeFormatError, NotesFormatError, OSError) as error:
        print(f"clubrator: error: {error}", file=sys.stderr)
        return 1


def _import(args: argparse.Namespace) -> int:
    imported: dict[tuple[date, int], Session] = {}
    for session in read_sessions(args.path):
        key = (session.date, session.sequence)
        if key in imported:
            raise InrangeFormatError(
                f"{args.path}: more than one file for {_name(session)}. "
                "Number them, such as 'shot_data 20261221-2.csv'"
            )
        imported[key] = session

    if not _database_is_ready(args.database):
        return 1
    stored = {(s.date, s.sequence): s for s in load_sessions(args.database)}
    changed = {key: s for key, s in imported.items() if stored.get(key) != s}
    replacing = [key for key in changed if key in stored]
    kept = set(replacing)
    if replacing:
        print("Warning: already stored, with different contents:", file=sys.stderr)
        for key in replacing:
            print(
                f"  {_name(stored[key])}\n"
                f"    stored: {_contents(stored[key])}\n"
                f"    new:    {_contents(changed[key])}",
                file=sys.stderr,
            )
        if _confirm("Replace the stored copies, including their notes?"):
            kept.clear()
    save_sessions(args.database, [s for key, s in changed.items() if key not in kept])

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
        print(f"{result + ':':<10} {_name(session)}   {_contents(session)}")
    return 0


def _summary(args: argparse.Namespace) -> int:
    if not _database_is_ready(args.database):
        return 1
    sessions = load_sessions(args.database)
    if not sessions:
        print(NO_SESSIONS)
        return 0

    shots = [shot for session in sessions for shot in session.shots]
    summaries = summarise_by_club(shots, args.metric, args.min_distance)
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

    if not _database_is_ready(args.database):
        return 1
    sessions = load_sessions(args.database)
    if not sessions:
        print(f"clubrator: error: {NO_SESSIONS}", file=sys.stderr)
        return 1

    session = sessions[-1]
    if args.session is not None:
        found = [s for s in sessions if (s.date, s.sequence) == args.session]
        if not found:
            stored = ", ".join(_name(s) for s in sessions)
            print(
                f"clubrator: error: session not found. Stored: {stored}",
                file=sys.stderr,
            )
            return 1
        session = found[0]

    suffix = f"-{session.sequence}" if session.sequence != 1 else ""
    output: Path = args.output or Path(f"report {session.date:%Y%m%d}{suffix}.pdf")
    if output.exists() and not _confirm(f"{output} already exists. Replace it?"):
        print("clubrator: error: report not written", file=sys.stderr)
        return 1
    output.write_bytes(create_report(sessions, session, args.metric))
    print(f"Report written to {output.absolute()}")
    return 0


def _database_is_ready(path: Path) -> bool:
    """Offer to create the database if it is missing."""
    if path.exists():
        return True
    if not _confirm(f"No database at {path.absolute()}. Create a blank one?"):
        print("clubrator: error: no database to use", file=sys.stderr)
        return False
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


def _name(session: Session) -> str:
    suffix = f" ({session.sequence})" if session.sequence != 1 else ""
    return f"{session.date}{suffix}"


def _remarks(summaries: Sequence[ClubSummary], min_distance: float | None) -> list[str]:
    """Say what the table leaves out."""
    remarks = []
    below = sum(s.below_minimum for s in summaries)
    if below:
        remarks.append(f"Shots left out, under {min_distance:g} m: {below}")
    missing = sum(s.missing for s in summaries)
    if missing:
        remarks.append(f"Shots left out, no recorded distance: {missing}")
    return remarks


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clubrator", description="Analyse shot data from the Inrange golf app."
    )
    database = argparse.ArgumentParser(add_help=False)
    database.add_argument(
        "--database",
        type=Path,
        default=DEFAULT_DATABASE,
        metavar="FILE",
        help="the database file to use (default: %(default)s in the current folder)",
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

    importer = commands.add_parser(
        "import", parents=[database], help="add Inrange exports to the database"
    )
    importer.add_argument("path", type=Path, help="a session .csv, or a folder of them")
    importer.set_defaults(run=_import)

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
        help="write a PDF about one session and all sessions combined",
    )
    report.add_argument(
        "--session",
        type=_session_key,
        metavar="YYYYMMDD",
        help="the session to report on, such as 20261221 or 20261221-2 "
        "(default: the latest)",
    )
    report.add_argument(
        "--output",
        type=Path,
        metavar="FILE",
        help="where to write the PDF (default: named after the session, "
        "in the current folder)",
    )
    report.set_defaults(run=_report)
    return parser


def _session_key(value: str) -> tuple[date, int]:
    match = re.fullmatch(r"(\d{8})(?:-(\d{1,2}))?", value)
    if match is None:
        raise argparse.ArgumentTypeError("must look like 20261221 or 20261221-2")
    return datetime.strptime(match[1], "%Y%m%d").date(), int(match[2] or 1)


def _distance(value: str) -> float:
    distance = float(value)
    if not math.isfinite(distance) or distance < 0:
        raise argparse.ArgumentTypeError("must be zero or more")
    return distance


def _format_table(summaries: Sequence[ClubSummary]) -> str:
    width = max([len("Club"), *(len(s.club) for s in summaries)])
    lines = [
        f"{'Club':<{width}}  {'Swing':<12}  {'Shots':>5}  "
        f"{'Lower 25%':>9}  {'Median':>7}  {'Upper 25%':>9}"
    ]
    for s in summaries:
        lines.append(
            f"{s.club:<{width}}  {s.swing or 'not recorded':<12}  {s.shots:>5}  "
            f"{_metres(s.lower_quartile):>9}  {_metres(s.median):>7}  "
            f"{_metres(s.upper_quartile):>9}"
        )
    return "\n".join(lines)


def _metres(value: float | None) -> str:
    return "--" if value is None else f"{value:.1f} m"
