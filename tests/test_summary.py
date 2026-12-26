from pathlib import Path

import pytest

from clubrator import (
    ClubSummary,
    DistanceMetric,
    Shot,
    SwingType,
    read_sessions,
    summarise_by_club,
)

FIXTURES = Path(__file__).parent / "fixtures"
QUARTER, HALF, FULL = SwingType.QUARTER, SwingType.HALF, SwingType.FULL


@pytest.fixture
def shots() -> list[Shot]:
    return [shot for session in read_sessions(FIXTURES) for shot in session.shots]


def test_summary_uses_flat_range_carry_by_default(shots: list[Shot]) -> None:
    # 9i full: 80. 9i not recorded: 40, 60.
    # 7i half: 40. 7i quarter: 20. 7i not recorded: 10, 30, 50 and one missing.
    assert summarise_by_club(shots) == [
        ClubSummary("9i", FULL, 1, 0, 0, 80, 80, 80),
        ClubSummary("9i", None, 2, 0, 0, 45, 50, 55),
        ClubSummary("7i", HALF, 1, 0, 0, 40, 40, 40),
        ClubSummary("7i", QUARTER, 1, 0, 0, 20, 20, 20),
        ClubSummary("7i", None, 3, 1, 0, 20, 30, 40),
    ]


def test_minimum_distance_is_inclusive_and_counted(shots: list[Shot]) -> None:
    summary = summarise_by_club(shots, min_distance=30)[4]
    assert summary == ClubSummary("7i", None, 2, 1, 1, 35, 40, 45)


def test_group_with_no_shots_left_is_still_listed(shots: list[Shot]) -> None:
    summaries = summarise_by_club(shots, min_distance=70)
    assert summaries[2] == ClubSummary("7i", HALF, 0, 0, 1, None, None, None)


@pytest.mark.parametrize(
    ("metric", "expected"),
    [
        (DistanceMetric.CARRY_RANGE, 45),
        (DistanceMetric.FLAT_CARRY_RANGE, 30),
        (DistanceMetric.CARRY_PREMIUM, 46),
        (DistanceMetric.FLAT_CARRY_PREMIUM, 31),
        (DistanceMetric.TOTAL_RANGE, 57),
        (DistanceMetric.FLAT_TOTAL_RANGE, 42),
        (DistanceMetric.TOTAL_PREMIUM, 58),
        (DistanceMetric.FLAT_TOTAL_PREMIUM, 43),
    ],
)
def test_each_metric_reads_its_own_column(
    shots: list[Shot], metric: DistanceMetric, expected: float
) -> None:
    assert shots[1].distance(metric) == expected


def test_no_shots() -> None:
    assert summarise_by_club([]) == []
