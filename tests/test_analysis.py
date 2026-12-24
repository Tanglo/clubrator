from dataclasses import replace
from pathlib import Path

import pytest

from clubrator import (
    CurveTendency,
    DistanceMetric,
    Mishits,
    Shot,
    SwingType,
    analyse_by_club,
    describe,
    medians_by_third,
    read_session,
    summarise_by_club,
)

FIXTURES = Path(__file__).parent / "fixtures"
TEMPLATE = read_session(FIXTURES / "shot_data 20260105.csv").shots[0]


def make_shots(*distances: float | None) -> list[Shot]:
    return [
        replace(TEMPLATE, number=number, flat_carry_range_m=distance)
        for number, distance in enumerate(distances, start=1)
    ]


def test_distribution() -> None:
    # The quartiles are 90 and 110, so outliers are below 60 or above 140.
    d = describe([200, 90, 59, None, 90, 100, 110, 110])
    assert (d.count, d.missing) == (7, 1)
    assert (d.lower_quartile, d.median, d.upper_quartile) == (90, 100, 110)
    assert (d.spread, d.relative_spread) == (20, 0.2)
    assert d.outliers == (59, 200)
    assert (d.lower_whisker, d.upper_whisker) == (90, 110)
    assert (d.lowest, d.highest) == (59, 200)


def test_value_on_the_cutoff_is_not_an_outlier() -> None:
    d = describe([60, 90, 90, 100, 110, 110, 140])
    assert (d.lower_cutoff, d.lower_whisker, d.upper_whisker) == (60, 60, 140)
    assert d.outliers == ()


@pytest.mark.parametrize("values", [[], [None]])
def test_distribution_of_nothing(values: list[float | None]) -> None:
    d = describe(values)
    assert (d.count, d.missing) == (0, len(values))
    assert d.median is d.spread is d.relative_spread is d.lowest is d.highest is None


def test_no_relative_spread_around_zero() -> None:
    assert describe([-1, 0, 1]).relative_spread is None


def test_mishit_is_below_the_cutoff_not_on_it() -> None:
    # Quartiles are 90 and 110, so the cut-off is 90 - 1.5 x 20 = 60.
    shots = make_shots(60, 90, 90, 100, 110, 110, 200)
    assert analyse_by_club(shots)[0].mishits == Mishits(60, (), None, 100)

    shots = make_shots(59, 90, 90, 100, 110, 110, 200, None)
    assert analyse_by_club(shots)[0].mishits == Mishits(60, (shots[0],), 59, 105)


def test_mishits_are_judged_within_each_swing() -> None:
    full = [replace(s, swing=SwingType.FULL) for s in make_shots(*[100] * 9, 50)]
    half = [replace(s, swing=SwingType.HALF) for s in make_shots(*[50] * 10)]
    analyses = analyse_by_club(full + half)
    assert [a.mishits.shots for a in analyses] == [(full[9],), ()]


def test_curve_counts_each_direction() -> None:
    curves = [-3.0, -1.0, 0.0, 2.0, None]
    shots = [replace(TEMPLATE, curve=curve) for curve in curves]
    assert analyse_by_club(shots)[0].curve == CurveTendency(2, 1, 1, 1, 1.5)


def test_thirds_follow_shot_order_and_skip_missing_distances() -> None:
    shots = make_shots(10, 20, None, 30, 40, 50, 60, 70)
    assert medians_by_third(reversed(shots)) == (15, 35, 60)


def test_too_few_shots_for_thirds() -> None:
    assert medians_by_third(make_shots(10, 20, None)) is None


def test_metric_is_used_throughout() -> None:
    shots = [replace(s, total_premium_m=7) for s in make_shots(10, 20, 30)]
    metric = DistanceMetric.TOTAL_PREMIUM
    assert analyse_by_club(shots, metric)[0].mishits.cutoff == 7
    assert medians_by_third(shots, metric) == (7, 7, 7)


@pytest.mark.parametrize("distances", [[], [None], [0, 0]])
def test_nothing_to_measure(distances: list[float | None]) -> None:
    for analysis in analyse_by_club(make_shots(*distances)):
        assert analysis.mishits.shots == ()


def test_order_matches_the_summary() -> None:
    shots = read_session(FIXTURES / "shot_data 20260112.csv").shots
    assert [a.summary for a in analyse_by_club(shots)] == summarise_by_club(shots)
