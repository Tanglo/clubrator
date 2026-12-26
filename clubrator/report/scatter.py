"""Scatter plots of one measurement against shot number."""

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass

from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, String
from reportlab.graphics.widgets.markers import Marker
from reportlab.lib.colors import Color, white
from reportlab.pdfbase.pdfmetrics import stringWidth

from clubrator.core.models import Shot, SwingType
from clubrator.report.style import AXIS, GRID, INK, MUTED, SWING_COLOURS

# Each swing has its own shape as well as colour, for anyone who needs it.
_SWING_SHAPES: dict[SwingType | None, tuple[str, float]] = {
    SwingType.QUARTER: ("FilledCircle", 5.5),
    SwingType.HALF: ("FilledSquare", 5),
    SwingType.FULL: ("FilledTriangle", 7.5),
    None: ("FilledCircle", 5.5),
}
_LEFT = 25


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
    width: float,
    height: float,
) -> Drawing:
    """Plot shots, with a marker for each swing type and a ring around mishits.

    Args:
        shots: The shots to plot. The title counts any without a value.
        mishits: Which of the shots to ring.
        measurement: What to plot against shot number.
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
        ([shot for shot in values if shot.swing == swing], _swing_marker(swing))
        for swing in _SWING_SHAPES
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
    swings: Collection[SwingType | None], has_mishits: bool, width: float
) -> Drawing:
    """Draw the key to the markers used by scatter.

    Args:
        swings: The swing types to include. None is a swing that was not recorded.
        has_mishits: Whether to include the ring around mishits.
        width: The width of the drawing, in points.
    """
    entries = [
        (_swing_marker(swing), swing or "not recorded")
        for swing in _SWING_SHAPES
        if swing in swings
    ]
    if has_mishits:
        entries.append((_mishit_marker(), "mishit"))

    drawing = Drawing(width, 18)
    x = 5.0
    for marker, label in entries:
        marker.x, marker.y = x, 11
        drawing.add(marker)
        drawing.add(String(x + 8, 8, label, fontSize=8, fillColor=MUTED))
        x += 8 + stringWidth(label, "Helvetica", 8) + 20
    return drawing


def _swing_marker(swing: SwingType | None) -> Marker:
    kind, size = _SWING_SHAPES[swing]
    # The thin white outline separates shots that overlap.
    return _marker(
        kind, size, fill=SWING_COLOURS[swing], outline=white, outline_width=0.4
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
