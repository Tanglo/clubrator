"""The practice report: sessions combined, then compared, then in detail."""

from collections.abc import Sequence
from functools import partial
from io import BytesIO
from itertools import batched, groupby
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
    SessionComparison,
    analyse_by_club,
    compare_sessions,
    describe,
    medians_by_third,
)
from clubrator.core.models import DistanceMetric, Session, Shot
from clubrator.core.summary import SWING_ORDER
from clubrator.report.boxplot import Box, box_plot, scale_for
from clubrator.report.scatter import Measurement, legend, scatter
from clubrator.report.style import GRID, INK, MUTED

_MARGIN = 45.0
_WIDTH = A4[0] - 2 * _MARGIN
_LABELS_WIDTH = 150.0
_ROW_HEIGHT = 15.0
_PLOT_HEIGHT = 138.0
_LOW_COUNT = 10  # medians and spreads of fewer shots are marked as unreliable
_BOXES_PER_PLOT = 25  # a taller plot might not fit on a page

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
    detailed: Sequence[Session] = (),
    metric: DistanceMetric = DistanceMetric.FLAT_CARRY_RANGE,
    scatter_plots: bool = False,
    compare: bool = False,
) -> bytes:
    """Build a PDF about the sessions combined, then each of the detailed ones.

    With compare, a comparison of the sessions comes before the detailed ones. A lone
    session is not combined if it is also detailed, because the tables would be the
    same. Scatter plots are only for the detailed sessions.
    """
    if compare:
        first, last = _session_name(sessions[0]), _session_name(sessions[-1])
        title = f"Session comparison, {first} to {last}"
    else:
        title = f"Practice report, {_session_name((detailed or sessions)[-1])}"
    story: list[Flowable] = [
        Paragraph(title, _TITLE),
        _text(f"Distances are {metric_name(metric).lower()}, in metres."),
    ]
    parts: list[list[Flowable]] = []
    combined = len(sessions) > 1 or not detailed
    if combined:
        parts.append(_combined_sessions(sessions, metric, chosen=compare))
    if compare:
        parts.append(_session_comparison(sessions, metric))
    parts += [
        _one_session(session, metric, scatter_plots, overview=not combined)
        for session in detailed
    ]
    for index, part in enumerate(parts):
        if index:
            story.append(PageBreak())
        story += part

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


def _combined_sessions(
    sessions: Sequence[Session], metric: DistanceMetric, chosen: bool
) -> list[Flowable]:
    """Every shot pooled. Chosen sessions are named, as others may lie between them."""
    shots = [shot for session in sessions for shot in session.shots]
    if chosen:
        name = "Sessions combined"
        source = ", ".join(_short_session_name(s) for s in sessions)
    else:
        name = "All sessions"
        source = f"{min(s.date for s in sessions)} to {max(s.date for s in sessions)}"
    analyses = analyse_by_club(shots, metric)
    return [
        Paragraph(f"{name}: {len(sessions)}, with {len(shots)} shots", _SECTION),
        _text(
            f"Every shot from {source}, pooled by club and swing. Mishits "
            "are worked out from the pooled shots, so counts can differ from those "
            "for a single session."
        ),
        *_overview(analyses, metric),
        *_tables(analyses, metric, one_session=False),
    ]


def _session_comparison(
    sessions: Sequence[Session], metric: DistanceMetric
) -> list[Flowable]:
    """For each club and swing, a table and box plots with a row for each session."""
    story: list[Flowable] = [
        Paragraph(f"Comparison of {len(sessions)} sessions", _SECTION),
        _text(
            f"{metric_name(metric)}, for each club and swing used in more than one "
            "session. Mishits are worked out within each session. Each plot has its "
            "own scale."
        ),
    ]
    comparisons = compare_sessions(sessions, metric)
    alone = [c for c in comparisons if len(c.sessions) == 1]
    if alone:
        names = ", ".join(f"{c.club} {c.swing or 'not recorded'}" for c in alone)
        story.append(_text(f"Used in only one session, so not compared: {names}."))
    compared = [c for c in comparisons if len(c.sessions) > 1]
    for club, group in groupby(compared, key=lambda c: c.club):
        before: list[Flowable] = [Paragraph(escape(club), _CLUB_TITLE)]
        for comparison in group:
            story.append(KeepTogether([*before, *_compared_swing(comparison, metric)]))
            before = []
    return story


def _compared_swing(
    comparison: SessionComparison, metric: DistanceMetric
) -> list[Flowable]:
    measurement = _distances(metric)[0]
    rows, boxes = [], []
    for session, analysis in comparison.sessions:
        d = _distribution(analysis, measurement)
        name = _short_session_name(session)
        boxes.append(Box(comparison.swing, d, name))
        rows.append(
            [
                name,
                str(d.count),
                _one_decimal(d.median),
                _one_decimal(d.spread),
                str(len(analysis.mishits.shots)),
            ]
        )
    title = f"Swing: {comparison.swing or 'not recorded'}"
    missing = sum(box.distribution.missing for box in boxes)
    if missing:
        title += f", no value for {missing}"
    block: list[Flowable] = [
        Paragraph(title, _MEASUREMENT_TITLE),
        _grid(["Session"], ["Shots", "Median", "Spread", "Mishits"], rows),
    ]
    scale = scale_for(box.distribution for box in boxes)
    if scale is not None:
        block += [
            box_plot(some, scale, "Distance (m)", _WIDTH)
            for some in batched(boxes, _BOXES_PER_PLOT)
        ]
    return block


def _one_session(
    session: Session, metric: DistanceMetric, scatter_plots: bool, overview: bool
) -> list[Flowable]:
    heading = f"This session, {_session_name(session)}: {len(session.shots)} shots"
    story: list[Flowable] = [Paragraph(heading, _SECTION)]
    if session.notes:
        story.append(_text(f"Notes: {session.notes}"))
    analyses = analyse_by_club(session.shots, metric)
    if overview:
        story += _overview(analyses, metric)
    story += _tables(analyses, metric, one_session=True)
    if scatter_plots:
        for club, group in groupby(analyses, key=lambda a: a.summary.club):
            story += _scatter_page(club, list(group), metric)
    return story


def _overview(
    analyses: Sequence[ClubAnalysis], metric: DistanceMetric
) -> list[Flowable]:
    """A table of median and spread, with a row for each club and columns of swings."""
    if not analyses:
        return []
    measurement = _distances(metric)[0]
    found = {
        (a.summary.club, a.summary.swing): _distribution(a, measurement)
        for a in analyses
    }
    clubs = dict.fromkeys(club for club, _ in found)
    used = {swing for _, swing in found}
    swings = [swing for swing in SWING_ORDER if swing in used]

    rows: list[list[str]] = []
    italics = []
    for row, club in enumerate(clubs, start=1):  # the headings are row 0
        cells = [club]
        for column, swing in enumerate(swings, start=1):
            d = found.get((club, swing))
            if d is None or d.median is None or d.spread is None:
                cells.append("--")
                continue
            cells.append(f"{d.median:.1f} ({d.spread:.1f})")
            if d.count < _LOW_COUNT:
                cell = (column, row)
                italics.append(("FONTNAME", cell, cell, "Helvetica-Oblique"))
        rows.append(cells)

    headings = [swing.capitalize() if swing else "Not recorded*" for swing in swings]
    table = _grid(["Club"], headings, rows)
    table.setStyle(TableStyle(italics))
    story: list[Flowable] = [
        Paragraph(f"{_distance_name(metric)} by club and swing", _TABLE_TITLE),
        _text(
            f"Median {metric_name(metric).lower()}, in metres, with the spread in "
            "brackets. Spread is the width of the middle half of the shots."
        ),
        table,
    ]
    if italics:
        note = (
            f"<i>Italics</i>: fewer than {_LOW_COUNT} shots, so the median and spread "
            "are unreliable."
        )
        story.append(Paragraph(note, _BODY))
    if None in used:
        story.append(
            _text(
                "* No swing type was noted for these shots, so they may mix full, half "
                "and quarter swings. If so, the median is not typical of any one "
                "swing, and the spread shows the mix of swings more than consistency."
            )
        )
    return story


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


def _short_session_name(session: Session) -> str:
    name = f"{session.date.day} {session.date:%b %Y}"
    return name if session.sequence == 1 else f"{name} ({session.sequence})"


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
