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

"""Horizontal box plots, with a row for each swing type or session."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from reportlab.graphics.charts.axes import XValueAxis
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
from reportlab.lib.colors import Color, linearlyInterpolatedColor, white
from reportlab.pdfbase.pdfmetrics import stringWidth

from clubrator.core.analysis import Distribution
from clubrator.report.style import AXIS, GRID, INK, MUTED

_LEFT = 80
_RIGHT = 8
_AXIS_HEIGHT = 16
_ROW_HEIGHT = 22
_BOX_HEIGHT = 11


@dataclass(frozen=True, slots=True)
class Box:
    """One row of a box plot."""

    label: str
    """What the row is."""
    distribution: Distribution
    """The values to draw."""
    colour: Color
    """The colour of the box and whiskers."""


@dataclass(frozen=True, slots=True)
class Scale:
    """The ends of an axis, which can be shared so that charts can be compared."""

    low: float
    """The lowest value on the axis."""
    high: float
    """The highest value on the axis."""


def scale_for(distributions: Iterable[Distribution]) -> Scale | None:
    """A scale from zero that fits every value, or None if there are no values.

    Args:
        distributions: Everything to be plotted on the scale.
    """
    ends = [
        end for d in distributions for end in (d.lowest, d.highest) if end is not None
    ]
    if not ends:
        return None
    low, high = min(0.0, *ends), max(0.0, *ends)
    return Scale(low, high if high > low else low + 1)


def box_plot(
    boxes: Sequence[Box], scale: Scale, axis_label: str, width: float
) -> Drawing:
    """Draw a row for each box, from top to bottom, above one axis.

    Args:
        boxes: The rows. One without any values has only its label.
        scale: The ends of the axis, which are rounded outwards.
        axis_label: What the axis shows, with its unit.
        width: The width of the drawing, in points. The height depends on the rows.
    """
    rows_height = len(boxes) * _ROW_HEIGHT
    drawing = Drawing(width, _AXIS_HEIGHT + rows_height)

    axis: Any = XValueAxis()  # its type stubs are incomplete
    axis.setPosition(_LEFT, _AXIS_HEIGHT, round(width) - _LEFT - _RIGHT)
    axis.valueMin, axis.valueMax = scale.low, scale.high
    axis.rangeRound = "both"
    axis.maximumTicks = 8
    axis.labelTextFormat = "%g"
    axis.labels.fontSize = 7
    axis.labels.fillColor = MUTED
    axis.strokeColor = AXIS
    axis.visibleAxis = False
    axis.visibleTicks = False
    axis.visibleGrid = True
    axis.gridStrokeColor = GRID
    axis.gridStart, axis.gridEnd = _AXIS_HEIGHT, _AXIS_HEIGHT + rows_height
    axis.configure([[(scale.low, 0), (scale.high, 0)]])
    axis.makeGrid(drawing)
    drawing.add(axis)
    drawing.add(String(0, 5, axis_label, fontSize=7, fillColor=MUTED))

    for index, box in enumerate(boxes):
        y = _AXIS_HEIGHT + rows_height - (index + 0.5) * _ROW_HEIGHT
        size = min(8, 8 * (_LEFT - 6) / max(stringWidth(box.label, "Helvetica", 8), 1))
        drawing.add(String(0, y - 3, box.label, fontSize=size, fillColor=INK))
        _draw_box(drawing, axis, y, box)
    return drawing


def _draw_box(drawing: Drawing, axis: Any, y: float, box: Box) -> None:
    d = box.distribution
    if (
        d.lower_quartile is None
        or d.median is None
        or d.upper_quartile is None
        or d.lower_whisker is None
        or d.upper_whisker is None
    ):
        return
    colour = box.colour
    left, middle, right = (
        axis.scale(value) for value in (d.lower_quartile, d.median, d.upper_quartile)
    )

    def line(x1: float, y1: float, x2: float, y2: float, ink: Color, w: float) -> None:
        drawing.add(Line(x1, y1, x2, y2, strokeColor=ink, strokeWidth=w))

    for whisker, edge in ((d.lower_whisker, left), (d.upper_whisker, right)):
        x = axis.scale(whisker)
        line(x, y, edge, y, colour, 1.2)
        line(x, y - _BOX_HEIGHT / 4, x, y + _BOX_HEIGHT / 4, colour, 1.2)
    body = Rect(left, y - _BOX_HEIGHT / 2, right - left, _BOX_HEIGHT)
    body.fillColor = linearlyInterpolatedColor(white, colour, 0, 1, 0.35)
    body.strokeColor = colour
    drawing.add(body)
    line(middle, y - _BOX_HEIGHT / 2, middle, y + _BOX_HEIGHT / 2, INK, 1.8)
    for value in d.outliers:
        x = axis.scale(value)
        drawing.add(Circle(x, y, 2, fillColor=None, strokeColor=INK, strokeWidth=0.8))
