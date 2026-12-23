import argparse
import math
import sys
from collections.abc import Sequence
from pathlib import Path

from clubrator.core.models import DistanceMetric
from clubrator.core.summary import ClubSummary, summarise_by_club
from clubrator.importers.inrange import InrangeFormatError, read_sessions
from clubrator.importers.notes import NotesFormatError


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        sessions = read_sessions(args.path)
    except (InrangeFormatError, NotesFormatError, OSError) as error:
        print(f"clubrator: error: {error}", file=sys.stderr)
        return 1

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
    commands = parser.add_subparsers(title="commands", required=True)
    summary = commands.add_parser(
        "summary", help="summarise distance by club and swing"
    )
    summary.add_argument("path", type=Path, help="a session .csv, or a folder of them")
    summary.add_argument(
        "--metric",
        type=DistanceMetric,
        choices=list(DistanceMetric),
        default=DistanceMetric.FLAT_CARRY_RANGE,
        metavar="METRIC",
        help=f"one of: {', '.join(DistanceMetric)} (default: %(default)s)",
    )
    summary.add_argument(
        "--min-distance",
        type=_distance,
        metavar="METRES",
        help="leave out shots shorter than this, using the chosen metric",
    )
    return parser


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
