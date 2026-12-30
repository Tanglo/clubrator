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

"""The practice report: sessions combined, then compared, then in detail.

The combined sessions and each detailed session have a chapter for each club.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from io import BytesIO
from itertools import batched, groupby
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import Color
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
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
    distances_by_third,
    medians_by_third,
)
from clubrator.core.models import DistanceMetric, Session, Shot
from clubrator.core.summary import all_swing_types
from clubrator.report.boxplot import Box, Scale, box_plot, scale_for
from clubrator.report.scatter import Measurement, legend, scatter
from clubrator.report.style import GRID, INK, MUTED, SwingStyle, swing_styles

_MARGIN = 45.0
_WIDTH = A4[0] - 2 * _MARGIN
_LABELS_WIDTH = 150.0
_ROW_HEIGHT = 15.0
_COLUMN_GAP = 6.0
_PLOT_HEIGHT = 138.0
_LOW_COUNT = 10  # figures from fewer shots are marked as unreliable
_NOTHING = "--"  # shown where there is no figure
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


@dataclass(frozen=True, slots=True)
class _Figure:
    """A table cell, in italics if it is worked out from too few shots."""

    text: str
    shots: int

    @property
    def is_low(self) -> bool:
        return self.shots < _LOW_COUNT and self.text != _NOTHING


type _Row = list[str | _Figure]


@dataclass(frozen=True, slots=True)
class _TableBlock:
    """A titled table, kept on one page with any plots of the same figures."""

    title: str
    label: str
    headings: Sequence[str]
    rows: list[_Row]
    plots: Sequence[Drawing] = ()
    style: ParagraphStyle = _TABLE_TITLE

    @property
    def has_low_counts(self) -> bool:
        return _has_low_counts(self.rows)

    def flowables(self) -> list[Flowable]:
        return [
            Paragraph(escape(self.title), self.style),
            _grid(self.label, self.headings, self.rows),
            *self.plots,
        ]


class _Document(SimpleDocTemplate):
    """Ends each page with its number, and the section or club chapter it is part of.

    Without this, nothing on the second page of a chapter would name the club.
    """

    _section = ""

    def afterFlowable(self, flowable: Flowable) -> None:
        if isinstance(flowable, Paragraph) and flowable.style is _SECTION:
            self._section = flowable.getPlainText()

    def afterPage(self) -> None:
        self.canv.setFont("Helvetica", 8)
        self.canv.setFillColor(MUTED)
        self.canv.drawString(_MARGIN, 25, self._section)
        self.canv.drawRightString(A4[0] - _MARGIN, 25, f"Page {self.page}")


def create_report(
    sessions: Sequence[Session],
    detailed: Sequence[Session] = (),
    metric: DistanceMetric = DistanceMetric.FLAT_CARRY_RANGE,
    scatter_plots: bool = False,
    compare: bool = False,
    compared: str | None = None,
    title: str | None = None,
    swing_types: Sequence[str] = (),
) -> bytes:
    """Build a PDF about the sessions combined, then each of the detailed ones.

    A lone session is not combined if it is also detailed, because the tables would be
    the same.

    Args:
        sessions: The sessions to combine, oldest first.
        detailed: The sessions to report on one at a time, after the combined ones.
        metric: The distance to use.
        scatter_plots: Whether to add scatter plots to each of the detailed sessions.
        compare: Whether to compare the sessions, before the detailed ones.
        compared: What is compared, for the title of a comparison. None works it out
            from the sessions.
        title: Replaces the usual title completely. None keeps the usual one.
        swing_types: The order of the swing types, which also decides their colours. Any
            others follow, in the order the shots use them.

    Raises:
        IndexError: There are no sessions to report on.
    """
    if compare:
        first, last = _session_name(sessions[0]), _session_name(sessions[-1])
        compared = compared or f"{len(sessions)} sessions from {first} to {last}"
        usual_title = f"Session comparison, {compared}"
    else:
        usual_title = f"Practice report, {_session_name((detailed or sessions)[-1])}"
    title = title or usual_title
    story: list[Flowable] = [
        Paragraph(escape(title), _TITLE),
        _text(f"Distances are {metric_name(metric).lower()}, in metres."),
    ]
    shots = [shot for s in (*sessions, *detailed) for shot in s.shots]
    swing_types = all_swing_types(shots, swing_types)
    parts: list[list[Flowable]] = []
    combined = len(sessions) > 1 or not detailed
    if combined:
        parts.append(
            _combined_sessions(
                sessions,
                metric,
                swing_types,
                chosen=compare,
                explain_change=bool(detailed),
            )
        )
    if compare:
        parts.append(_session_comparison(sessions, metric, swing_types))
    parts += [
        _one_session(session, metric, swing_types, scatter_plots, first=not combined)
        for session in detailed
    ]
    for index, part in enumerate(parts):
        if index:
            story.append(PageBreak())
        story += part

    output = BytesIO()
    _Document(
        output,
        pagesize=A4,
        leftMargin=_MARGIN - 6,  # ReportLab pads its frame by 6 points
        rightMargin=_MARGIN - 6,
        topMargin=_MARGIN,
        bottomMargin=_MARGIN,
        title=title,
        creator="Clubrator",
    ).build(story)
    return output.getvalue()


def _combined_sessions(
    sessions: Sequence[Session],
    metric: DistanceMetric,
    swing_types: Sequence[str],
    chosen: bool,
    explain_change: bool,
) -> list[Flowable]:
    """Every shot pooled. Chosen sessions are named, as others may lie between them.

    Args:
        sessions: The sessions to pool, oldest first.
        metric: The distance to use.
        swing_types: Every swing type, in order.
        chosen: Whether these are only some of the sessions, chosen by the user.
        explain_change: Whether to explain change through a session, which only the
            reports on each session show.
    """
    shots = [shot for session in sessions for shot in session.shots]
    if chosen:
        name = "Sessions combined"
        source = ", ".join(_short_session_name(s) for s in sessions)
    else:
        name = "All sessions"
        source = f"{min(s.date for s in sessions)} to {max(s.date for s in sessions)}"
    heading = Paragraph(f"{name}: {len(sessions)}, with {len(shots)} shots", _SECTION)
    analyses = analyse_by_club(shots, metric, swing_types)
    if not analyses:
        return [heading, _text("No shots.")]
    return [
        heading,
        _text(
            f"Every shot from {source}, pooled by club and swing. Mishits "
            "are worked out from the pooled shots, so counts can differ from those "
            "for a single session."
        ),
        *_overview(analyses, metric, swing_types),
        *_swing_warning(analyses),
        *_explanations(metric, explain_change),
        PageBreak(),
        *_club_chapters(analyses, metric, swing_types, name.lower()),
    ]


def _session_comparison(
    sessions: Sequence[Session], metric: DistanceMetric, swing_types: Sequence[str]
) -> list[Flowable]:
    """For each club and swing, a table and box plots with a row for each session.

    Args:
        sessions: The sessions to compare.
        metric: The distance to use.
        swing_types: Every swing type, in order.
    """
    story: list[Flowable] = [
        Paragraph(f"Comparison of {len(sessions)} sessions", _SECTION),
        _text(
            f"{metric_name(metric)}, for each club and swing used in more than one "
            "session. Mishits are worked out within each session. Each plot has its "
            "own scale."
        ),
    ]
    comparisons = compare_sessions(sessions, metric, swing_types)
    styles = swing_styles(swing_types)
    alone = [c for c in comparisons if len(c.sessions) == 1]
    if alone:
        names = ", ".join(f"{c.club} {c.swing or 'not recorded'}" for c in alone)
        story.append(_text(f"Used in only one session, so not compared: {names}."))
    blocks = [
        (c.club, _compared_swing(c, metric, styles[c.swing].colour))
        for c in comparisons
        if len(c.sessions) > 1
    ]
    story += _low_count_note([block for _, block in blocks])
    for club, group in groupby(blocks, key=lambda pair: pair[0]):
        before: list[Flowable] = [Paragraph(escape(club), _CLUB_TITLE)]
        for _, block in group:
            story.append(KeepTogether([*before, *block.flowables()]))
            before = []
    return story


def _compared_swing(
    comparison: SessionComparison, metric: DistanceMetric, colour: Color
) -> _TableBlock:
    measurement = _distances(metric)[0]
    rows: list[_Row] = []
    boxes = []
    for session, analysis in comparison.sessions:
        d = _distribution(analysis, measurement)
        name = _short_session_name(session)
        boxes.append(Box(name, d, colour))
        figures = [
            _one_decimal(d.median),
            _one_decimal(d.spread),
            str(len(analysis.mishits.shots)),
        ]
        rows.append([name, str(d.count), *_figures(figures, d.count)])
    title = f"Swing: {comparison.swing or 'not recorded'}"
    missing = sum(box.distribution.missing for box in boxes)
    if missing:
        title += f", no value for {missing}"
    scale = scale_for(box.distribution for box in boxes)
    return _TableBlock(
        title,
        "Session",
        ["Shots", "Median", "Spread", "Mishits"],
        rows,
        plots=[
            box_plot(some, scale, "Distance (m)", _WIDTH)
            for some in batched(boxes, _BOXES_PER_PLOT)
        ]
        if scale is not None
        else [],
        style=_MEASUREMENT_TITLE,
    )


def _one_session(
    session: Session,
    metric: DistanceMetric,
    swing_types: Sequence[str],
    scatter_plots: bool,
    first: bool,
) -> list[Flowable]:
    """Everything about one session.

    Args:
        session: The session to report on.
        metric: The distance to use.
        swing_types: Every swing type, in order.
        scatter_plots: Whether to add a page of scatter plots for each club.
        first: Whether this is the start of the report, which is the only place the
            overview and explanations are needed.
    """
    name = _session_name(session)
    heading = f"This session, {name}: {len(session.shots)} shots"
    story: list[Flowable] = [Paragraph(heading, _SECTION)]
    if session.notes:
        story.append(_text(f"Notes: {session.notes}"))
    analyses = analyse_by_club(session.shots, metric, swing_types)
    if not analyses:
        return [*story, _text("No shots.")]
    if first:
        story += _overview(analyses, metric, swing_types)
    story += _swing_warning(analyses)
    if first:
        story += [*_explanations(metric, explain_change=True), PageBreak()]
    return story + _club_chapters(
        analyses,
        metric,
        swing_types,
        name,
        one_session=True,
        scatter_plots=scatter_plots,
    )


def _overview(
    analyses: Sequence[ClubAnalysis], metric: DistanceMetric, swing_types: Sequence[str]
) -> list[Flowable]:
    """A table of median and spread, with a row for each club and columns of swings.

    The columns continue in another table when there are too many to fit.

    Args:
        analyses: The clubs and swings to include, in the order of the rows.
        metric: The distance to use.
        swing_types: Every swing type, in order.
    """
    measurement = _distances(metric)[0]
    found = {
        (a.summary.club, a.summary.swing): _distribution(a, measurement)
        for a in analyses
    }
    clubs = dict.fromkeys(club for club, _ in found)
    used = {swing for _, swing in found}
    swings = [swing for swing in (*swing_types, None) if swing in used]

    rows: list[_Row] = []
    for club in clubs:
        row: _Row = [club]
        for swing in swings:
            d = found.get((club, swing))
            if d is None or d.median is None or d.spread is None:
                row.append(_NOTHING)
            else:
                row.append(_Figure(f"{d.median:.1f} ({d.spread:.1f})", d.count))
        rows.append(row)

    headings = [swing.capitalize() if swing else "Not recorded*" for swing in swings]
    story: list[Flowable] = [
        Paragraph(f"{_distance_name(metric)} by club and swing", _TABLE_TITLE),
        _text(
            f"Median {metric_name(metric).lower()}, in metres, with the spread in "
            "brackets. Spread is the width of the middle half of the shots."
        ),
    ]
    columns = _columns_that_fit(headings, rows)
    for start in range(0, len(headings), columns):
        end = start + columns
        some = [[row[0], *row[start + 1 : end + 1]] for row in rows]
        story.append(_grid("Club", headings[start:end], some))
    if _has_low_counts(rows):
        note = (
            f"<i>Italics</i>: fewer than {_LOW_COUNT} shots, so the median and spread "
            "are unreliable."
        )
        story.append(Paragraph(note, _BODY))
    if None in used:
        story.append(
            _text(
                "* No swing type was noted for these shots, so they may mix different "
                "swings. If so, the median is not typical of any one "
                "swing, and the spread shows the mix of swings more than consistency."
            )
        )
    return story


def metric_name(metric: DistanceMetric) -> str:
    """Such as "Flat carry, range ball".

    Args:
        metric: The distance to name.
    """
    ball = metric.rpartition("-")[2]
    return f"{_distance_name(metric)}, {ball} ball"


def _distance_name(metric: DistanceMetric) -> str:
    """Such as "Flat carry".

    Args:
        metric: The distance to name, without its ball.
    """
    return metric.rpartition("-")[0].replace("-", " ").capitalize()


def _session_name(session: Session) -> str:
    name = f"{session.date.day} {session.date:%B %Y}"
    return name if session.sequence == 1 else f"{name}, session {session.sequence}"


def _short_session_name(session: Session) -> str:
    name = f"{session.date.day} {session.date:%b %Y}"
    return name if session.sequence == 1 else f"{name} ({session.sequence})"


def _swing_warning(analyses: Sequence[ClubAnalysis]) -> list[Flowable]:
    if all(a.summary.swing is not None for a in analyses):
        return []
    return [
        _text(
            'Shots with swing "not recorded" may mix different swings. '
            "If so, their spread, mishits and change through the session "
            "say little."
        )
    ]


def _explanations(metric: DistanceMetric, explain_change: bool) -> list[Flowable]:
    """What the club chapters show, given once so that no chapter repeats it.

    Args:
        metric: The distance used in the report.
        explain_change: Whether to explain change through a session.
    """
    explanations = [
        (
            "Distance and consistency",
            "Half of the shots are between the lower and upper 25% marks. Spread is "
            "the gap between them. As a share of the median, it can be compared across "
            "swings. In the box plots, the box is that middle half, the dark line is "
            "the median, and the whiskers reach the furthest shots within 1.5 times "
            "the spread. Circles are shots beyond that. On the left of a "
            f"{_distance_name(metric).lower()} plot, they are the mishits. The scales "
            "are the same for every club.",
        ),
        (
            "Mishits",
            "A mishit is an unusually short shot for its club and swing: more than 1.5 "
            "times the spread below the lower 25% mark. When the spread is wide, few "
            "or no shots can count as mishits, however poor.",
        ),
    ]
    if explain_change:
        explanations.append(
            (
                "Change through the session",
                "Median distance in the first, middle and last third of the shots with "
                "each club and swing. This shows that distance changed, but not why.",
            )
        )
    explanations.append(
        (
            "Curve",
            "Share of shots curving each way, and the average size of the curve "
            "ignoring direction. Inrange does not state the unit.",
        )
    )
    return [
        Paragraph("Reading the club pages", _TABLE_TITLE),
        *(
            Paragraph(f"<b>{title}:</b> {escape(text)}", _BODY)
            for title, text in explanations
        ),
    ]


def _club_chapters(
    analyses: Sequence[ClubAnalysis],
    metric: DistanceMetric,
    swing_types: Sequence[str],
    source: str,
    one_session: bool = False,
    scatter_plots: bool = False,
) -> list[Flowable]:
    """Everything about each club in turn, with each club starting a page.

    Args:
        analyses: The clubs and swings to include, with those of a club together.
        metric: The distance to use.
        swing_types: Every swing type, in order.
        source: Which shots these are, because the same club can have a chapter for the
            combined sessions and for each session.
        one_session: Whether to show change through the session.
        scatter_plots: Whether to add a page of scatter plots for each club.
    """
    measurements = [(m, "Distance (m)") for m in _distances(metric)]
    measurements.append((_LAUNCH_ANGLE, "Angle (degrees)"))
    scales = [
        scale_for(_distribution(a, measurement) for a in analyses)
        for measurement, _ in measurements
    ]

    styles = swing_styles(swing_types)
    story: list[Flowable] = []
    for club, group in groupby(analyses, key=lambda a: a.summary.club):
        swings = list(group)
        consistency = [
            _consistency(swings, measurement, axis_label, scale, styles)
            for (measurement, axis_label), scale in zip(
                measurements, scales, strict=True
            )
        ]
        others = [_mishits(swings)]
        if one_session:
            others.append(_change(swings, metric))
        others.append(_curve(swings))

        if story:
            story.append(PageBreak())
        before: list[Flowable] = [
            Paragraph(escape(f"{club}, {source}"), _SECTION),
            *_low_count_note([*consistency, *others]),
            Paragraph("Distance and consistency", _TABLE_TITLE),
        ]
        for block in (*consistency, *others):
            story.append(KeepTogether([*before, *block.flowables()]))
            before = []
        if scatter_plots:
            story += _scatter_page(club, swings, metric, styles)
    return story


def _consistency(
    analyses: Sequence[ClubAnalysis],
    measurement: Measurement,
    axis_label: str,
    scale: Scale | None,
    styles: Mapping[str | None, SwingStyle],
) -> _TableBlock:
    boxes = [
        Box(
            _swing_name(a),
            _distribution(a, measurement),
            styles[a.summary.swing].colour,
        )
        for a in analyses
    ]
    title = measurement.title
    missing = sum(box.distribution.missing for box in boxes)
    if missing:
        title += f", no value for {missing}"
    rows: list[_Row] = []
    for box in boxes:
        d = box.distribution
        figures = [
            _one_decimal(d.lower_quartile),
            _one_decimal(d.median),
            _one_decimal(d.upper_quartile),
            _one_decimal(d.spread),
            _percent(d.relative_spread),
        ]
        rows.append([box.label, str(d.count), *_figures(figures, d.count)])
    return _TableBlock(
        title,
        "Swing",
        ["Shots", "Lower 25%", "Median", "Upper 25%", "Spread", "Spread %"],
        rows,
        plots=[
            box_plot(some, scale, axis_label, _WIDTH)
            for some in batched(boxes, _BOXES_PER_PLOT)
        ]
        if scale is not None
        else [],
        style=_MEASUREMENT_TITLE,
    )


def _mishits(analyses: Sequence[ClubAnalysis]) -> _TableBlock:
    rows: list[_Row] = []
    for a in analyses:
        shots, mishits = a.summary.shots, len(a.mishits.shots)
        rows.append(
            [
                _swing_name(a),
                _Figure(_cutoff(a.mishits.cutoff), shots),
                _Figure(str(mishits), shots),
                _Figure(_share(mishits, shots), shots),
                _Figure(_one_decimal(a.mishits.median), mishits),
                _Figure(_one_decimal(a.mishits.median_of_others), shots - mishits),
            ]
        )
    headings = ["Cut-off", "Mishits", "Share", "Mishit median", "Other median"]
    return _TableBlock("Mishits", "Swing", headings, rows)


def _change(analyses: Sequence[ClubAnalysis], metric: DistanceMetric) -> _TableBlock:
    rows: list[_Row] = []
    for a in analyses:
        thirds = distances_by_third(a.shots, metric)
        medians = medians_by_third(a.shots, metric)
        if thirds is None or medians is None:
            rows.append([_swing_name(a), *[_NOTHING] * 4])
            continue
        counts = [len(third) for third in thirds]
        rows.append(
            [
                _swing_name(a),
                *(
                    _Figure(_one_decimal(value), count)
                    for value, count in zip(medians, counts, strict=True)
                ),
                _Figure(f"{medians[2] - medians[0]:+.1f}", min(counts[0], counts[2])),
            ]
        )
    headings = ["First third", "Middle third", "Last third", "Change"]
    return _TableBlock("Change through the session", "Swing", headings, rows)


def _curve(analyses: Sequence[ClubAnalysis]) -> _TableBlock:
    rows: list[_Row] = []
    for a in analyses:
        count = a.curve.left + a.curve.straight + a.curve.right
        figures = [
            _share(a.curve.left, count),
            _share(a.curve.straight, count),
            _share(a.curve.right, count),
            _one_decimal(a.curve.mean_size),
        ]
        rows.append([_swing_name(a), *_figures(figures, count)])
    headings = ["Left", "Straight", "Right", "Average size"]
    return _TableBlock("Curve", "Swing", headings, rows)


def _distribution(analysis: ClubAnalysis, measurement: Measurement) -> Distribution:
    return describe(measurement.value(shot) for shot in analysis.shots)


def _distances(metric: DistanceMetric) -> list[Measurement]:
    """The chosen metric, then the total distance.

    Args:
        metric: The chosen metric. If it is the total distance, it is given only once.
    """
    return [
        Measurement(metric_name(m), "m", partial(Shot.distance, metric=m))
        for m in dict.fromkeys([metric, DistanceMetric.FLAT_TOTAL_RANGE])
    ]


_LAUNCH_ANGLE = Measurement(
    "Launch angle, range ball", "degrees", lambda shot: shot.launch_angle_range_deg
)


def _scatter_page(
    club: str,
    analyses: Sequence[ClubAnalysis],
    metric: DistanceMetric,
    styles: Mapping[str | None, SwingStyle],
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
    used = {a.summary.swing for a in analyses}
    styles = {swing: style for swing, style in styles.items() if swing in used}
    key = legend(styles, bool(mishits), _WIDTH)
    # The first line of the key is allowed for. Any more take space from the plots.
    height = _PLOT_HEIGHT - (key.height - 18) / len(measurements)
    return [
        PageBreak(),
        Paragraph(f"{escape(club)}: every shot, by shot number", _SECTION),
        key,
        *(scatter(shots, mishits, m, styles, _WIDTH, height) for m in measurements),
    ]


def _figures(texts: Sequence[str], shots: int) -> list[_Figure]:
    """Cells that are all worked out from the same number of shots.

    Args:
        texts: The text of each cell.
        shots: How many shots are behind them all.
    """
    return [_Figure(text, shots) for text in texts]


def _has_low_counts(rows: Sequence[_Row]) -> bool:
    return any(isinstance(cell, _Figure) and cell.is_low for r in rows for cell in r)


def _low_count_note(blocks: Sequence[_TableBlock]) -> list[Flowable]:
    """One note for all of the tables, if any figure is in italics.

    Args:
        blocks: The tables the note is for.
    """
    if not any(block.has_low_counts for block in blocks):
        return []
    note = (
        f"<i>Italics</i>: worked out from fewer than {_LOW_COUNT} shots, so unreliable."
    )
    return [Paragraph(note, _BODY)]


def _columns_that_fit(headings: Sequence[str], rows: Sequence[_Row]) -> int:
    """How many columns of figures, all of one width, fit in a table. At least one.

    Args:
        headings: The headings of the columns of figures.
        rows: The cells of each row, starting with its label.
    """
    cells = [c.text if isinstance(c, _Figure) else c for row in rows for c in row[1:]]
    widest = max(
        *(stringWidth(heading, "Helvetica-Bold", 9) for heading in headings),
        *(stringWidth(cell, "Helvetica", 9) for cell in cells),
    )
    return max(1, int((_WIDTH - _LABELS_WIDTH) // (widest + _COLUMN_GAP)))


def _grid(label: str, headings: Sequence[str], rows: Sequence[_Row]) -> Table:
    """A table with a column of labels, then columns of figures.

    Args:
        label: The heading of the column of labels.
        headings: The headings of the other columns.
        rows: The cells of each row, starting with its label.
    """
    italics = [
        ("FONTNAME", (column, row), (column, row), "Helvetica-Oblique")
        for row, cells in enumerate(rows, start=1)  # the headings are row 0
        for column, cell in enumerate(cells)
        if isinstance(cell, _Figure) and cell.is_low
    ]
    text = [[c.text if isinstance(c, _Figure) else c for c in row] for row in rows]
    width = (_WIDTH - _LABELS_WIDTH) / len(headings)
    return Table(
        [[label, *headings], *text],
        colWidths=[_LABELS_WIDTH] + [width] * len(headings),
        rowHeights=_ROW_HEIGHT,
        style=TableStyle(
            [("ALIGN", (1, 0), (-1, -1), "RIGHT"), *italics], parent=_TABLE_STYLE
        ),
        repeatRows=1,
        spaceAfter=6,
    )


def _text(text: str) -> Paragraph:
    return Paragraph(escape(text), _BODY)


def _swing_name(analysis: ClubAnalysis) -> str:
    return analysis.summary.swing or "not recorded"


def _one_decimal(value: float | None) -> str:
    return _NOTHING if value is None else f"{value:.1f}"


def _cutoff(value: float | None) -> str:
    """A cut-off at or below zero can never be reached.

    Args:
        value: The cut-off, or None if there is none.
    """
    return "none" if value is not None and value <= 0 else _one_decimal(value)


def _percent(value: float | None) -> str:
    return _NOTHING if value is None else f"{value:.0%}"


def _share(count: int, total: int) -> str:
    return _percent(count / total if total else None)
