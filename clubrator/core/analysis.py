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

"""Consistency, mishits, curve, change through a session, and between sessions."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from statistics import fmean, median

from clubrator.core.models import DistanceMetric, Session, Shot
from clubrator.core.summary import ClubSummary, quartiles, summarise_by_club


@dataclass(frozen=True, slots=True)
class Distribution:
    """How the values of one measurement are spread out.

    Outliers are more than 1.5 x IQR outside the quartiles, where the IQR is the
    interquartile range, the width of the middle half. The whiskers are the furthest
    values that are not outliers. Everything is None when there are no values.
    """

    count: int
    """How many values there are, not counting missing ones."""
    missing: int
    """How many values are missing."""
    lower_quartile: float | None
    """A quarter of the values are at or below this."""
    median: float | None
    """The middle value."""
    upper_quartile: float | None
    """A quarter of the values are at or above this."""
    lower_whisker: float | None
    """The lowest value that is not an outlier."""
    upper_whisker: float | None
    """The highest value that is not an outlier."""
    outliers: tuple[float, ...]
    """The outliers at both ends, lowest first."""

    @property
    def spread(self) -> float | None:
        """The interquartile range."""
        if self.lower_quartile is None or self.upper_quartile is None:
            return None
        return self.upper_quartile - self.lower_quartile

    @property
    def relative_spread(self) -> float | None:
        """The spread as a fraction of the median, to compare unlike swings."""
        if self.spread is None or not self.median:
            return None
        return self.spread / self.median

    @property
    def lower_cutoff(self) -> float | None:
        """Values below this are outliers."""
        if self.lower_quartile is None or self.spread is None:
            return None
        return self.lower_quartile - 1.5 * self.spread

    @property
    def lowest(self) -> float | None:
        """The lowest value, including outliers."""
        return min(self.outliers + _present(self.lower_whisker), default=None)

    @property
    def highest(self) -> float | None:
        """The highest value, including outliers."""
        return max(self.outliers + _present(self.upper_whisker), default=None)


@dataclass(frozen=True, slots=True)
class Mishits:
    """Unusually short shots: outliers below the lower quartile.

    Distances are in metres, and None where there are no shots to measure.
    """

    cutoff: float | None
    """Shots shorter than this are mishits. It can be below zero."""
    shots: tuple[Shot, ...]
    """The mishits."""
    median: float | None
    """The median distance of the mishits."""
    median_of_others: float | None
    """The median distance of the shots that are not mishits."""


@dataclass(frozen=True, slots=True)
class CurveTendency:
    """How many shots curved each way, and the average size ignoring direction."""

    left: int
    """How many shots curved left."""
    straight: int
    """How many shots had a curve of zero."""
    right: int
    """How many shots curved right."""
    missing: int
    """How many shots had no curve recorded."""
    mean_size: float | None
    """The average size, in Inrange's unit, or None without any curves."""


@dataclass(frozen=True, slots=True)
class ClubAnalysis:
    """Everything measured for one club and swing type."""

    summary: ClubSummary
    """The club, the swing type and the distance statistics."""
    shots: tuple[Shot, ...]
    """Every shot with the club and swing type, including mishits."""
    mishits: Mishits
    """The unusually short shots."""
    curve: CurveTendency
    """Which way the shots curved."""


@dataclass(frozen=True, slots=True)
class SessionComparison:
    """One club and swing type, analysed separately for each session that used it."""

    club: str
    """The club name."""
    swing: str | None
    """The swing type, or None if it was not recorded."""
    sessions: tuple[tuple[Session, ClubAnalysis], ...]
    """Each session that used them, oldest first, with its own analysis."""


def analyse_by_club(
    shots: Iterable[Shot],
    metric: DistanceMetric = DistanceMetric.FLAT_CARRY_RANGE,
    swing_types: Sequence[str] = (),
) -> list[ClubAnalysis]:
    """Analyse each club and swing type, in the same order as summarise_by_club.

    Args:
        shots: The shots to analyse. Those from several sessions are pooled.
        metric: The distance to use for the summary and mishits.
        swing_types: The order of the swing types, as for summarise_by_club.
    """
    shots = tuple(shots)
    groups: defaultdict[tuple[str, str | None], list[Shot]] = defaultdict(list)
    for shot in shots:
        groups[shot.club, shot.swing].append(shot)
    return [
        ClubAnalysis(
            summary=summary,
            shots=tuple(group),
            mishits=_find_mishits(group, metric),
            curve=_curve_tendency(group),
        )
        for summary in summarise_by_club(shots, metric, swing_types=swing_types)
        for group in [groups[summary.club, summary.swing]]
    ]


def compare_sessions(
    sessions: Iterable[Session],
    metric: DistanceMetric = DistanceMetric.FLAT_CARRY_RANGE,
    swing_types: Sequence[str] = (),
) -> list[SessionComparison]:
    """Compare each club and swing type between sessions, oldest first.

    The clubs and swings are in the same order as summarise_by_club. Those used in
    only one session are included. Mishits are found within each session.

    Args:
        sessions: The sessions to compare, in any order.
        metric: The distance to use for the summaries and mishits.
        swing_types: The order of the swing types, as for summarise_by_club.
    """
    ordered = sorted(sessions, key=lambda session: (session.date, session.sequence))
    found: defaultdict[tuple[str, str | None], list[tuple[Session, ClubAnalysis]]] = (
        defaultdict(list)
    )
    for session in ordered:
        for analysis in analyse_by_club(session.shots, metric):
            key = analysis.summary.club, analysis.summary.swing
            found[key].append((session, analysis))
    shots = [shot for session in ordered for shot in session.shots]
    return [
        SessionComparison(s.club, s.swing, tuple(found[s.club, s.swing]))
        for s in summarise_by_club(shots, metric, swing_types=swing_types)
    ]


def describe(values: Iterable[float | None]) -> Distribution:
    """Find the quartiles, whiskers and outliers, leaving out missing values.

    Args:
        values: The values, in any order. None marks a missing value, which is counted.
    """
    values = list(values)
    recorded = sorted(value for value in values if value is not None)
    lower, middle, upper = quartiles(recorded)
    outliers: list[float] = []
    inside: list[float] = []
    if lower is not None and upper is not None:
        reach = 1.5 * (upper - lower)
        for value in recorded:
            usual = lower - reach <= value <= upper + reach
            (inside if usual else outliers).append(value)
    return Distribution(
        count=len(recorded),
        missing=len(values) - len(recorded),
        lower_quartile=lower,
        median=middle,
        upper_quartile=upper,
        lower_whisker=min(inside, default=None),
        upper_whisker=max(inside, default=None),
        outliers=tuple(outliers),
    )


def distances_by_third(
    shots: Iterable[Shot], metric: DistanceMetric = DistanceMetric.FLAT_CARRY_RANGE
) -> tuple[list[float], list[float], list[float]] | None:
    """Distances in the first, middle and last third of one session's shots.

    None if fewer than three shots have a distance.

    Args:
        shots: The shots, in any order. They are put in order of shot number.
        metric: The distance to use.
    """
    ordered = sorted(shots, key=lambda shot: shot.number)
    distances = [d for shot in ordered if (d := shot.distance(metric)) is not None]
    count = len(distances)
    if count < 3:
        return None
    first, second = count // 3, 2 * count // 3
    return distances[:first], distances[first:second], distances[second:]


def medians_by_third(
    shots: Iterable[Shot], metric: DistanceMetric = DistanceMetric.FLAT_CARRY_RANGE
) -> tuple[float, float, float] | None:
    """Median distance in the first, middle and last third of one session's shots.

    None if fewer than three shots have a distance.

    Args:
        shots: The shots, in any order. They are put in order of shot number.
        metric: The distance to use.
    """
    thirds = distances_by_third(shots, metric)
    if thirds is None:
        return None
    first, middle, last = thirds
    return median(first), median(middle), median(last)


def _find_mishits(shots: Sequence[Shot], metric: DistanceMetric) -> Mishits:
    distances = {shot: shot.distance(metric) for shot in shots}
    cutoff = describe(distances.values()).lower_cutoff
    if cutoff is None:
        return Mishits(None, (), None, None)
    recorded = {shot: d for shot, d in distances.items() if d is not None}
    mishits = {shot: d for shot, d in recorded.items() if d < cutoff}
    return Mishits(
        cutoff=cutoff,
        shots=tuple(mishits),
        median=median(mishits.values()) if mishits else None,
        median_of_others=median(d for d in recorded.values() if d >= cutoff),
    )


def _curve_tendency(shots: Sequence[Shot]) -> CurveTendency:
    curves = [shot.curve for shot in shots if shot.curve is not None]
    return CurveTendency(
        left=sum(curve < 0 for curve in curves),
        straight=sum(curve == 0 for curve in curves),
        right=sum(curve > 0 for curve in curves),
        missing=len(shots) - len(curves),
        mean_size=fmean(abs(curve) for curve in curves) if curves else None,
    )


def _present(value: float | None) -> tuple[float, ...]:
    return () if value is None else (value,)
