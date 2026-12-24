"""The practice report: one session in detail, then every session combined."""

from collections.abc import Sequence
from functools import partial
from io import BytesIO
from itertools import groupby
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    CondPageBreak,
    Flowable,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Table,
    TableStyle,
)

from clubrator.core.analysis import (
    ClubAnalysis,
    Distribution,
    analyse_by_club,
    describe,
    medians_by_third,
)
from clubrator.core.models import DistanceMetric, Session, Shot
from clubrator.report.boxplot import Box, box_plot, scale_for
from clubrator.report.scatter import Measurement, legend, scatter
from clubrator.report.style import GRID, INK, MUTED

_MARGIN = 45.0
_WIDTH = A4[0] - 2 * _MARGIN
_LABELS_WIDTH = 150.0
_ROW_HEIGHT = 15.0
_PLOT_HEIGHT = 138.0

_BODY = ParagraphStyle(
    "Body", fontName="Helvetica", fontSize=9, leading=12, textColor=MUTED, spaceAfter=6
)
_TITLE = ParagraphStyle(
    "Title", fontName="Helvetica-Bold", fontSize=18, leading=22, spaceAfter=10
)
_SECTION = ParagraphStyle(
    "Section", _TITLE, fontSize=14, leading=18, spaceBefore=6, spaceAfter=8
)
_TABLE_TITLE = ParagraphStyle(
    "TableTitle", _TITLE, fontSize=11, leading=14, spaceBefore=12, spaceAfter=4
)
_CLUB_TITLE = ParagraphStyle(
    "ClubTitle", _TITLE, fontSize=12, leading=15, spaceBefore=12, spaceAfter=3
)
_MEASUREMENT_TITLE = ParagraphStyle(
    "MeasurementTitle", _TITLE, fontSize=9, leading=12, spaceBefore=6, spaceAfter=2
)
_TABLE_STYLE = TableStyle(
    [
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
        ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
        ("TEXTCOLOR", (0, 0), (-1, -1), INK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, GRID),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]
)


def create_report(
    sessions: Sequence[Session],
    session: Session,
    metric: DistanceMetric = DistanceMetric.FLAT_CARRY_RANGE,
) -> bytes:
    """Build a PDF about one session, followed by all the sessions combined."""
    title = f"Practice report, {_session_name(session)}"
    story: list[Flowable] = [
        Paragraph(title, _TITLE),
        _text(f"Distances are {metric_name(metric).lower()}, in metres."),
    ]
    if session.notes:
        story.append(_text(f"Notes: {session.notes}"))

    story.append(Paragraph(f"This session: {len(session.shots)} shots", _SECTION))
    analyses = analyse_by_club(session.shots, metric)
    story += _tables(analyses, metric, one_session=True)
    for club, group in groupby(analyses, key=lambda a: a.summary.club):
        story += _scatter_page(club, list(group), metric)

    shots = [shot for each in sessions for shot in each.shots]
    heading = f"All sessions: {len(sessions)}, with {len(shots)} shots"
    story += [PageBreak(), Paragraph(heading, _SECTION)]
    if len(sessions) == 1:
        story.append(
            _text("Only one session is stored, so there is nothing to combine.")
        )
    else:
        first, last = min(s.date for s in sessions), max(s.date for s in sessions)
        story.append(
            _text(
                f"Every shot from {first} to {last}, pooled by club and swing. Mishits "
                "are worked out again from the pooled shots, so counts can differ from "
                "those for a single session."
            )
        )
        story += _tables(analyse_by_club(shots, metric), metric, one_session=False)

    output = BytesIO()
    SimpleDocTemplate(
        output,
        pagesize=A4,
        leftMargin=_MARGIN - 6,  # ReportLab pads its frame by 6 points
        rightMargin=_MARGIN - 6,
        topMargin=_MARGIN,
        bottomMargin=_MARGIN,
        title=title,
        creator="Clubrator",
    ).build(story, onFirstPage=_page_number, onLaterPages=_page_number)
    return output.getvalue()


def metric_name(metric: DistanceMetric) -> str:
    """Such as "Flat carry, range ball"."""
    ball = metric.rpartition("-")[2]
    return f"{_distance_name(metric)}, {ball} ball"


def _distance_name(metric: DistanceMetric) -> str:
    """Such as "Flat carry"."""
    return metric.rpartition("-")[0].replace("-", " ").capitalize()


def _session_name(session: Session) -> str:
    name = f"{session.date.day} {session.date:%B %Y}"
    return name if session.sequence == 1 else f"{name}, session {session.sequence}"


def _tables(
    analyses: Sequence[ClubAnalysis],
    metric: DistanceMetric,
    one_session: bool,
) -> list[Flowable]:
    if not analyses:
        return [_text("No shots.")]
    story: list[Flowable] = []
    if any(a.summary.swing is None for a in analyses):
        story.append(
            _text(
                'Shots with swing "not recorded" may mix quarter, half and full '
                "swings. If so, their spread, mishits and change through the session "
                "say little."
            )
        )

    story += _consistency(analyses, metric)
    story += _table(
        "Mishits",
        "A mishit is an unusually short shot for its club and swing: more than 1.5 "
        "times the spread below the lower 25% mark. When the spread is wide, few or "
        "no shots can count as mishits, however poor.",
        ["Cut-off", "Mishits", "Share", "Mishit median", "Other median"],
        [
            _row(
                a,
                _cutoff(a.mishits.cutoff),
                str(len(a.mishits.shots)),
                _share(len(a.mishits.shots), a.summary.shots),
                _one_decimal(a.mishits.median),
                _one_decimal(a.mishits.median_of_others),
            )
            for a in analyses
        ],
    )

    if one_session:
        rows = []
        for a in analyses:
            thirds = medians_by_third(a.shots, metric)
            if thirds is None:
                rows.append(_row(a, "--", "--", "--", "--"))
            else:
                change = f"{thirds[2] - thirds[0]:+.1f}"
                rows.append(_row(a, *(_one_decimal(third) for third in thirds), change))
        story += _table(
            "Change through the session",
            "Median distance in the first, middle and last third of the shots with "
            "each club and swing. This shows that distance changed, but not why.",
            ["First third", "Middle third", "Last third", "Change"],
            rows,
        )

    curved = [(a, a.curve.left + a.curve.straight + a.curve.right) for a in analyses]
    story += _table(
        "Curve",
        "Share of shots curving each way, and the average size of the curve ignoring "
        "direction. Inrange does not state the unit.",
        ["Left", "Straight", "Right", "Average size"],
        [
            _row(
                a,
                _share(a.curve.left, count),
                _share(a.curve.straight, count),
                _share(a.curve.right, count),
                _one_decimal(a.curve.mean_size),
            )
            for a, count in curved
        ],
    )
    return story


def _consistency(
    analyses: Sequence[ClubAnalysis], metric: DistanceMetric
) -> list[Flowable]:
    """For each club, a table and box plots of each distance and the launch angle."""
    measurements = [(m, "Distance (m)") for m in _distances(metric)]
    measurements.append((_LAUNCH_ANGLE, "Angle (degrees)"))
    scales = [
        scale_for(_distribution(a, measurement) for a in analyses)
        for measurement, _ in measurements
    ]

    before: list[Flowable] = [
        Paragraph("Distance and consistency", _TABLE_TITLE),
        _text(
            "Half of the shots are between the lower and upper 25% marks. Spread is "
            "the gap between them. As a share of the median, it can be compared across "
            "swings. In the box plots, the box is that middle half, the dark line is "
            "the median, and the whiskers reach the furthest shots within 1.5 times "
            "the spread. Circles are shots beyond that. On the left of a "
            f"{_distance_name(metric).lower()} plot, they are the mishits. The scales "
            "are the same for every club."
        ),
    ]
    story: list[Flowable] = []
    for club, group in groupby(analyses, key=lambda a: a.summary.club):
        before.append(Paragraph(escape(club), _CLUB_TITLE))
        swings = list(group)
        for (measurement, axis_label), scale in zip(measurements, scales, strict=True):
            boxes = [
                Box(a.summary.swing, _distribution(a, measurement)) for a in swings
            ]
            title = measurement.title
            missing = sum(box.distribution.missing for box in boxes)
            if missing:
                title += f", no value for {missing}"
            block = [
                *before,
                Paragraph(title, _MEASUREMENT_TITLE),
                _consistency_table(boxes),
            ]
            if scale is not None:
                block.append(box_plot(boxes, scale, axis_label, _WIDTH))
            story.append(KeepTogether(block))
            before = []
    return story


def _distribution(analysis: ClubAnalysis, measurement: Measurement) -> Distribution:
    return describe(measurement.value(shot) for shot in analysis.shots)


def _consistency_table(boxes: Sequence[Box]) -> Table:
    return _grid(
        ["Swing"],
        ["Shots", "Lower 25%", "Median", "Upper 25%", "Spread", "Spread %"],
        [
            [
                box.swing or "not recorded",
                str(d.count),
                _one_decimal(d.lower_quartile),
                _one_decimal(d.median),
                _one_decimal(d.upper_quartile),
                _one_decimal(d.spread),
                _percent(d.relative_spread),
            ]
            for box in boxes
            for d in [box.distribution]
        ],
    )


def _distances(metric: DistanceMetric) -> list[Measurement]:
    """The chosen metric, then the total distance."""
    return [
        Measurement(metric_name(m), "m", partial(Shot.distance, metric=m))
        for m in dict.fromkeys([metric, DistanceMetric.FLAT_TOTAL_RANGE])
    ]


_LAUNCH_ANGLE = Measurement(
    "Launch angle, range ball", "degrees", lambda shot: shot.launch_angle_range_deg
)


def _scatter_page(
    club: str, analyses: Sequence[ClubAnalysis], metric: DistanceMetric
) -> list[Flowable]:
    shots = [shot for a in analyses for shot in a.shots]
    mishits = {shot for a in analyses for shot in a.mishits.shots}
    measurements = [
        *_distances(metric),
        Measurement("Apex, range ball", "m", lambda shot: shot.apex_range_m),
        _LAUNCH_ANGLE,
        Measurement(
            "Curve",
            "right is positive, left is negative",
            lambda shot: shot.curve,
            signed=True,
        ),
    ]
    return [
        PageBreak(),
        Paragraph(f"{escape(club)}: every shot, by shot number", _SECTION),
        legend({a.summary.swing for a in analyses}, bool(mishits), _WIDTH),
        *(scatter(shots, mishits, m, _WIDTH, _PLOT_HEIGHT) for m in measurements),
    ]


def _table(
    title: str,
    explanation: str,
    headings: Sequence[str],
    rows: list[list[str]],
) -> list[Flowable]:
    """A titled table whose first two columns are the club and swing."""
    return [
        CondPageBreak(110),  # keeps the title with at least the first few rows
        Paragraph(title, _TABLE_TITLE),
        _text(explanation),
        _grid(["Club", "Swing"], headings, rows),
    ]


def _grid(
    labels: Sequence[str], headings: Sequence[str], rows: list[list[str]]
) -> Table:
    """A table with columns of labels on the left, then columns of figures."""
    label_width = _LABELS_WIDTH / len(labels)
    width = (_WIDTH - _LABELS_WIDTH) / len(headings)
    return Table(
        [[*labels, *headings], *rows],
        colWidths=[label_width] * len(labels) + [width] * len(headings),
        rowHeights=_ROW_HEIGHT,
        style=TableStyle(
            [("ALIGN", (len(labels), 0), (-1, -1), "RIGHT")], parent=_TABLE_STYLE
        ),
        repeatRows=1,
        spaceAfter=6,
    )


def _text(text: str) -> Paragraph:
    return Paragraph(escape(text), _BODY)


def _page_number(canvas: Canvas, document: SimpleDocTemplate) -> None:
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(A4[0] - _MARGIN, 25, f"Page {document.page}")


def _row(analysis: ClubAnalysis, *cells: str) -> list[str]:
    return [analysis.summary.club, analysis.summary.swing or "not recorded", *cells]


def _one_decimal(value: float | None) -> str:
    return "--" if value is None else f"{value:.1f}"


def _cutoff(value: float | None) -> str:
    """A cut-off at or below zero can never be reached."""
    return "none" if value is not None and value <= 0 else _one_decimal(value)


def _percent(value: float | None) -> str:
    return "--" if value is None else f"{value:.0%}"


def _share(count: int, total: int) -> str:
    return _percent(count / total if total else None)
