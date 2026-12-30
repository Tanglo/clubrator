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

"""Scatter plots of one measurement against shot number."""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass

from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, String
from reportlab.graphics.widgets.markers import Marker
from reportlab.lib.colors import Color, white
from reportlab.pdfbase.pdfmetrics import stringWidth

from clubrator.core.models import Shot
from clubrator.report.style import AXIS, GRID, INK, MUTED, SwingStyle

_LEFT = 25
_LEGEND_LINE = 13


@dataclass(frozen=True, slots=True)
class Measurement:
    """Something to plot. Signed values get an axis centred on zero."""

    title: str
    """What is measured."""
    unit: str
    """The unit, shown in brackets after the title."""
    value: Callable[[Shot], float | None]
    """Gives the value for a shot, or None if it has none."""
    signed: bool = False
    """Whether values can be negative, such as for left and right."""


def scatter(
    shots: Sequence[Shot],
    mishits: Collection[Shot],
    measurement: Measurement,
    styles: Mapping[str | None, SwingStyle],
    width: float,
    height: float,
) -> Drawing:
    """Plot shots, with a marker for each swing type and a ring around mishits.

    Args:
        shots: The shots to plot. The title counts any without a value.
        mishits: Which of the shots to ring.
        measurement: What to plot against shot number.
        styles: The style of every swing type used.
        width: The width of the drawing, in points.
        height: The height of the drawing, in points.
    """
    values = {
        shot: value for shot in shots if (value := measurement.value(shot)) is not None
    }
    title = f"{measurement.title} ({measurement.unit})"
    if len(values) < len(shots):
        title += f", no value for {len(shots) - len(values)}"
    drawing = Drawing(width, height)
    drawing.add(
        String(_LEFT, height - 10, title, fontName="Helvetica-Bold", fontSize=9)
    )
    if not values:
        drawing.add(String(_LEFT, height - 25, "Nothing recorded", fontSize=8))
        return drawing

    series = [
        ([shot for shot in values if shot.swing == swing], _swing_marker(style))
        for swing, style in styles.items()
    ]
    series.append(([shot for shot in values if shot in mishits], _mishit_marker()))
    series = [(group, marker) for group, marker in series if group]

    plot = LinePlot()
    plot.x, plot.y = _LEFT, 18
    plot.width, plot.height = round(width) - _LEFT - 5, round(height) - 40
    plot.data = [[(s.number, values[s]) for s in group] for group, _ in series]
    plot.joinedLines = 0
    for index, (_, marker) in enumerate(series):
        plot.lines[index].symbol = marker

    x_axis, y_axis = plot.xValueAxis, plot.yValueAxis
    last_shot = max(shot.number for shot in shots)
    x_axis.valueMin, x_axis.valueMax = 0, max(last_shot, 1)
    if last_shot <= 10:
        x_axis.valueStep = 1  # there is no such thing as half a shot
    low, high = min(0.0, *values.values()), max(0.0, *values.values())
    if measurement.signed:
        high = max(high, -low)
        low = -high
    y_axis.valueMin, y_axis.valueMax = low, high if high > low else low + 1
    y_axis.maximumTicks = 5
    y_axis.visibleGrid = True
    y_axis.gridStrokeColor = GRID
    y_axis.visibleAxis = False
    x_axis.joinAxisMode = "bottom"
    for axis in (x_axis, y_axis):
        axis.rangeRound = "both"
        axis.labelTextFormat = "%g"
        axis.visibleTicks = False
        axis.strokeColor = AXIS
        axis.labels.fontSize = 7
        axis.labels.fillColor = MUTED
    drawing.add(plot)
    return drawing


def legend(
    styles: Mapping[str | None, SwingStyle], has_mishits: bool, width: float
) -> Drawing:
    """Draw the key to the markers used by scatter, on as many lines as it needs.

    Args:
        styles: The styles to include. None is a swing that was not recorded.
        has_mishits: Whether to include the ring around mishits.
        width: The width of the drawing, in points.
    """
    entries = [
        (_swing_marker(style), swing or "not recorded")
        for swing, style in styles.items()
    ]
    if has_mishits:
        entries.append((_mishit_marker(), "mishit"))

    placed = []
    x, line = 5.0, 0
    for marker, label in entries:
        label_width = stringWidth(label, "Helvetica", 8)
        if x > 5 and x + 8 + label_width > width:
            x, line = 5.0, line + 1
        placed.append((marker, label, x, line))
        x += 8 + label_width + 20

    height = 18 + line * _LEGEND_LINE
    drawing = Drawing(width, height)
    for marker, label, x, line in placed:
        y = height - 7 - line * _LEGEND_LINE
        marker.x, marker.y = x, y
        drawing.add(marker)
        drawing.add(String(x + 8, y - 3, label, fontSize=8, fillColor=MUTED))
    return drawing


def _swing_marker(style: SwingStyle) -> Marker:
    # The thin white outline separates shots that overlap.
    return _marker(
        style.shape, style.size, fill=style.colour, outline=white, outline_width=0.4
    )


def _mishit_marker() -> Marker:
    return _marker("Circle", 10, fill=None, outline=INK, outline_width=0.8)


def _marker(
    kind: str, size: float, fill: Color | None, outline: Color, outline_width: float
) -> Marker:
    marker = Marker()
    marker.kind = kind
    marker.size = size
    marker.fillColor = fill
    marker.strokeColor = outline
    marker.strokeWidth = outline_width
    return marker
