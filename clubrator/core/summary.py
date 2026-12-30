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

"""The median and quartiles of distance, by club and swing type."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from statistics import quantiles

from clubrator.core.models import DistanceMetric, Shot


@dataclass(frozen=True, slots=True)
class ClubSummary:
    """Distance statistics for one club and swing type, in metres.

    A swing of None means the swing was not recorded. The
    statistics are None when no shots were left to summarise.
    """

    club: str
    """The club name."""
    swing: str | None
    """The swing type, or None if it was not recorded."""
    shots: int
    """How many shots the statistics are worked out from."""
    missing: int
    """How many shots were left out because no distance was recorded."""
    below_minimum: int
    """How many shots were left out for being too short."""
    lower_quartile: float | None
    """A quarter of the shots are at or below this distance."""
    median: float | None
    """The middle distance."""
    upper_quartile: float | None
    """A quarter of the shots are at or above this distance."""


def summarise_by_club(
    shots: Iterable[Shot],
    metric: DistanceMetric = DistanceMetric.FLAT_CARRY_RANGE,
    min_distance: float | None = None,
    swing_types: Sequence[str] = (),
) -> list[ClubSummary]:
    """Summarise shots for each club, split by swing type.

    Clubs are ordered by their longest median, then by swing type, with swings that were
    not recorded last.

    Args:
        shots: The shots to summarise, from any number of sessions.
        metric: The distance to use.
        min_distance: Shots shorter than this, in metres, are left out of the
            statistics, but counted. None includes every shot.
        swing_types: The order of the swing types. Any others follow, in the order the
            shots use them.
    """
    shots = tuple(shots)
    order: list[str | None] = [*all_swing_types(shots, swing_types), None]
    groups: defaultdict[tuple[str, str | None], list[float | None]]
    groups = defaultdict(list)
    for shot in shots:
        groups[shot.club, shot.swing].append(shot.distance(metric))

    summaries = [
        _summarise(club, swing, distances, min_distance)
        for (club, swing), distances in groups.items()
    ]
    longest: defaultdict[str, float] = defaultdict(float)
    for s in summaries:
        longest[s.club] = max(longest[s.club], s.median or 0.0)
    return sorted(
        summaries,
        key=lambda s: (-longest[s.club], s.club, order.index(s.swing)),
    )


def all_swing_types(shots: Iterable[Shot], swing_types: Sequence[str]) -> list[str]:
    """The swing types given, then any others in the order the shots use them.

    Args:
        shots: The shots, which may use swing types that were not given.
        swing_types: The swing types that come first, whether or not they are used.
    """
    used = (shot.swing for shot in shots if shot.swing is not None)
    return list(dict.fromkeys([*swing_types, *used]))


def _summarise(
    club: str,
    swing: str | None,
    distances: list[float | None],
    min_distance: float | None,
) -> ClubSummary:
    recorded = [d for d in distances if d is not None]
    used = [d for d in recorded if min_distance is None or d >= min_distance]
    lower, median, upper = quartiles(used)
    return ClubSummary(
        club=club,
        swing=swing,
        shots=len(used),
        missing=len(distances) - len(recorded),
        below_minimum=len(recorded) - len(used),
        lower_quartile=lower,
        median=median,
        upper_quartile=upper,
    )


def quartiles(
    values: list[float],
) -> tuple[float, float, float] | tuple[None, None, None]:
    """Lower quartile, median and upper quartile, or None for each without values.

    Args:
        values: The values, in any order.
    """
    if not values:
        return None, None, None
    if len(values) == 1:  # quantiles() needs two values before Python 3.13
        return values[0], values[0], values[0]
    lower, median, upper = quantiles(values, n=4, method="inclusive")
    return lower, median, upper
