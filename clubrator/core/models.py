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

"""Shots and sessions, and the choices of distance."""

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


@dataclass(frozen=True, slots=True)
class Shot:
    """One shot. None means no value was recorded.

    "Flat", "range ball" and "premium ball" are explained under DistanceMetric. The
    fields ending in _raw have been empty in every export seen so far. They are kept as
    text until their format is known.
    """

    number: int
    """The shot number in the export."""
    club: str
    """The club name as Inrange gives it, or "Unknown" if there was none."""

    carry_range_m: float | None
    """Carry with the range ball, in metres."""
    flat_carry_range_m: float | None
    """Flat carry with the range ball, in metres."""
    carry_premium_m: float | None
    """Carry converted to a premium ball, in metres."""
    flat_carry_premium_m: float | None
    """Flat carry converted to a premium ball, in metres."""
    total_range_m: float | None
    """Total distance with the range ball, in metres."""
    flat_total_range_m: float | None
    """Flat total distance with the range ball, in metres."""
    total_premium_m: float | None
    """Total distance converted to a premium ball, in metres."""
    flat_total_premium_m: float | None
    """Flat total distance converted to a premium ball, in metres."""

    apex_range_m: float | None
    """Greatest height with the range ball, in metres."""
    apex_premium_m: float | None
    """Greatest height converted to a premium ball, in metres."""
    ball_speed_range_kph: float | None
    """Ball speed with the range ball, in km/h."""
    ball_speed_premium_kph: float | None
    """Ball speed converted to a premium ball, in km/h."""
    launch_angle_range_deg: float | None
    """Launch angle with the range ball, in degrees."""
    launch_angle_premium_deg: float | None
    """Launch angle converted to a premium ball, in degrees."""

    curve: float | None
    """Positive is right, negative is left. Inrange does not state the unit."""

    strokes_gained_raw: str | None
    """Strokes gained, as unparsed text."""
    launch_direction_raw: str | None
    """Launch direction, as unparsed text."""
    from_centre_raw: str | None
    """Distance from the centre, as unparsed text."""
    proximity_to_hole_raw: str | None
    """Distance from the hole, as unparsed text."""
    target_raw: str | None
    """The target, as unparsed text."""

    swing: str | None = None
    """The player's own name for the type of swing, such as "half", from their notes.
    None means the swing was not recorded."""

    def distance(self, metric: DistanceMetric) -> float | None:
        """One of the distances of this shot, in metres, or None if it was not recorded.

        Args:
            metric: Which distance to give.
        """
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
    """The day of the session, from the filename of the export."""
    sequence: int
    """Which session of that day it is, from 1."""
    shots: tuple[Shot, ...]
    """The shots, in the order of the export."""
    notes: str | None = None
    """Free text from the player's notes file, or None without any."""
