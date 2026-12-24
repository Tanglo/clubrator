from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from statistics import quantiles

from clubrator.core.models import DistanceMetric, Shot, SwingType

_SWING_ORDER = (SwingType.FULL, SwingType.HALF, SwingType.QUARTER, None)


@dataclass(frozen=True, slots=True)
class ClubSummary:
    """Distance statistics for one club and swing type, in metres.

    A swing of None means the swing was not recorded. The
    statistics are None when no shots were left to summarise.
    """

    club: str
    swing: SwingType | None
    shots: int
    missing: int
    below_minimum: int
    lower_quartile: float | None
    median: float | None
    upper_quartile: float | None


def summarise_by_club(
    shots: Iterable[Shot],
    metric: DistanceMetric = DistanceMetric.FLAT_CARRY_RANGE,
    min_distance: float | None = None,
) -> list[ClubSummary]:
    """Summarise shots for each club, split by swing type.

    Clubs are ordered by their longest median, then from full to quarter swings.

    Shots shorter than min_distance are left out of the statistics, but counted.
    """
    groups: defaultdict[tuple[str, SwingType | None], list[float | None]]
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
        key=lambda s: (-longest[s.club], s.club, _SWING_ORDER.index(s.swing)),
    )


def _summarise(
    club: str,
    swing: SwingType | None,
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
    """Lower quartile, median and upper quartile, or None for each without values."""
    if not values:
        return None, None, None
    if len(values) == 1:  # quantiles() needs two values before Python 3.13
        return values[0], values[0], values[0]
    lower, median, upper = quantiles(values, n=4, method="inclusive")
    return lower, median, upper
