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

"""Colours shared by the tables and charts, and the look of each swing type."""

from collections.abc import Sequence
from dataclasses import dataclass

from reportlab.lib.colors import Color, HexColor

INK = HexColor(0x191919)
MUTED = HexColor(0x666666)
AXIS = HexColor(0x999999)
GRID = HexColor(0xE5E5E5)

# The order keeps neighbours apart for people who are colour blind.
_COLOURS = (
    HexColor(0x257DE0),  # blue
    HexColor(0xF47230),  # orange
    HexColor(0x00B894),  # aqua
    HexColor(0xF2A600),  # yellow
    HexColor(0xEE7FAC),  # pink
    HexColor(0x008A17),  # green
    HexColor(0x6A4CE2),  # violet
    HexColor(0xEC4647),  # red
)
# ReportLab's names, with sizes that look alike. There is one fewer than the colours, so
# that a colour gets another shape each time it is used again.
_SHAPES = (
    ("FilledCircle", 5.5),
    ("FilledSquare", 5.0),
    ("FilledTriangle", 7.5),
    ("FilledDiamond", 7.0),
    ("FilledStarFive", 8.0),
    ("FilledPentagon", 6.5),
    ("FilledCross", 7.0),
)


@dataclass(frozen=True, slots=True)
class SwingStyle:
    """How a swing type is drawn. The shape is for anyone who needs more than colour."""

    colour: Color
    """The colour of its box plots and markers."""
    shape: str
    """The kind of marker, as ReportLab names it."""
    size: float
    """The size of the marker, in points."""


def swing_styles(swing_types: Sequence[str]) -> dict[str | None, SwingStyle]:
    """The style of each swing type, ending with None for a swing not recorded.

    A style depends only on the position, so a swing type keeps its look as others are
    added after it. The first 56 are all different.

    Args:
        swing_types: Every swing type, in order.
    """
    styles: dict[str | None, SwingStyle] = {}
    for index, swing in enumerate(swing_types):
        shape, size = _SHAPES[index % len(_SHAPES)]
        styles[swing] = SwingStyle(_COLOURS[index % len(_COLOURS)], shape, size)
    styles[None] = SwingStyle(HexColor(0x8C8C8C), "FilledCircle", 5.5)
    return styles
