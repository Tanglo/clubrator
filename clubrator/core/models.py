from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class DistanceMetric(StrEnum):
    """The distances Inrange reports for each shot.

    "Range" is the range ball as hit and "premium" is Inrange's conversion to a
    premium ball. "Flat" removes the effect of hitting from above the landing area.
    """

    CARRY_RANGE = "carry-range"
    FLAT_CARRY_RANGE = "flat-carry-range"
    CARRY_PREMIUM = "carry-premium"
    FLAT_CARRY_PREMIUM = "flat-carry-premium"
    TOTAL_RANGE = "total-range"
    FLAT_TOTAL_RANGE = "flat-total-range"
    TOTAL_PREMIUM = "total-premium"
    FLAT_TOTAL_PREMIUM = "flat-total-premium"


class SwingType(StrEnum):
    """How long a swing the player intended. Inrange does not record this."""

    QUARTER = "quarter"
    HALF = "half"
    FULL = "full"


@dataclass(frozen=True, slots=True)
class Shot:
    """One shot. Distances are in metres, and None means no value was recorded."""

    number: int
    club: str

    carry_range_m: float | None
    flat_carry_range_m: float | None
    carry_premium_m: float | None
    flat_carry_premium_m: float | None
    total_range_m: float | None
    flat_total_range_m: float | None
    total_premium_m: float | None
    flat_total_premium_m: float | None

    apex_range_m: float | None
    apex_premium_m: float | None
    ball_speed_range_kph: float | None
    ball_speed_premium_kph: float | None
    launch_angle_range_deg: float | None
    launch_angle_premium_deg: float | None

    # Positive is right, negative is left. Inrange does not state the unit.
    curve: float | None

    # Empty in every export seen so far, so the format is unknown. Kept as text.
    strokes_gained_raw: str | None
    launch_direction_raw: str | None
    from_centre_raw: str | None
    proximity_to_hole_raw: str | None
    target_raw: str | None

    # From the player's notes. None means the swing was not recorded.
    swing: SwingType | None = None

    def distance(self, metric: DistanceMetric) -> float | None:
        match metric:
            case DistanceMetric.CARRY_RANGE:
                return self.carry_range_m
            case DistanceMetric.FLAT_CARRY_RANGE:
                return self.flat_carry_range_m
            case DistanceMetric.CARRY_PREMIUM:
                return self.carry_premium_m
            case DistanceMetric.FLAT_CARRY_PREMIUM:
                return self.flat_carry_premium_m
            case DistanceMetric.TOTAL_RANGE:
                return self.total_range_m
            case DistanceMetric.FLAT_TOTAL_RANGE:
                return self.flat_total_range_m
            case DistanceMetric.TOTAL_PREMIUM:
                return self.total_premium_m
            case DistanceMetric.FLAT_TOTAL_PREMIUM:
                return self.flat_total_premium_m


@dataclass(frozen=True, slots=True)
class Session:
    """The shots from one export. Sequence separates sessions on the same day."""

    date: date
    sequence: int
    shots: tuple[Shot, ...]
    notes: str | None = None
