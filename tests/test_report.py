import base64
import re
import zlib
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest

from clubrator import (
    DistanceMetric,
    Session,
    SwingType,
    compare_sessions,
    describe,
    read_session,
    read_sessions,
)
from clubrator.report import create_report
from clubrator.report.boxplot import Scale, scale_for

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def sessions() -> list[Session]:
    return read_sessions(FIXTURES)


def page_text(pdf: bytes) -> list[str]:
    """The text on each page, one string per line."""
    pages = []
    for stream in re.findall(rb"stream\r?\n(.*?)endstream", pdf, re.DOTALL):
        content = zlib.decompress(base64.a85decode(stream.strip().removesuffix(b"~>")))
        strings = re.findall(rb"\(((?:[^\\()]|\\.)*)\) Tj", content)
        pages.append("\n".join(_unescape(string) for string in strings))
    return pages


def _unescape(string: bytes) -> str:
    string = re.sub(rb"\\(\d{3})", lambda m: bytes([int(m[1], 8)]), string)
    return re.sub(rb"\\(.)", rb"\1", string).decode("cp1252")


def test_report_covers_everything_then_the_session(sessions: list[Session]) -> None:
    text = "\n".join(page_text(create_report(sessions, [sessions[1]])))
    assert "Practice report, 12 January 2026" in text
    everything, session = text.split("This session, 12 January 2026: 4 shots")
    assert "All sessions: 2, with 9 shots" in everything
    assert "Notes: Ground floor, 50% effort = easy" in session
    assert "Notes:" not in everything
    assert "Change through the session" in session
    assert "Change through the session" not in everything
    for part in (session, everything):
        assert "Flat carry, range ball, no value for 1\n" in part
        assert "Flat total, range ball, no value for 1\n" in part
        assert "Launch angle, range ball\n" in part


def test_report_covers_only_everything_by_default(sessions: list[Session]) -> None:
    for stored in (sessions, sessions[:1]):
        text = "\n".join(page_text(create_report(stored)))
        assert f"All sessions: {len(stored)}, with " in text
        assert "Distance and consistency" in text
        assert "This session" not in text


def test_each_detailed_session_starts_a_page(sessions: list[Session]) -> None:
    pages = page_text(create_report(sessions, sessions))
    starts = [page for page in pages if "This session, " in page]
    assert ["5 January 2026" in page for page in starts] == [True, False]
    assert ["12 January 2026" in page for page in starts] == [False, True]
    assert "All sessions" in pages[0]
    assert "All sessions" not in "\n".join(starts)
    assert "by shot number" not in "\n".join(pages)


def test_overview_is_the_first_data_and_not_repeated(sessions: list[Session]) -> None:
    title = "Flat carry by club and swing"
    for pdf in (
        create_report(sessions),
        create_report(sessions, sessions),
        create_report(sessions, sessions, compare=True),
        create_report(sessions[:1], sessions[:1]),
    ):
        pages = page_text(pdf)
        assert "\n".join(pages).count(title) == 1
        assert title in pages[0].split("Distance and consistency")[0]


def test_overview_table(sessions: list[Session]) -> None:
    [page, *_] = page_text(create_report(sessions))
    table = page.split("by club and swing")[2].split("Distance and consistency")[0]
    assert "Club\nFull\nHalf\nQuarter\nNot recorded*\n" in table
    assert "\n9i\n80.0 (0.0)\n--\n--\n50.0 (10.0)\n" in table
    assert "fewer than 10 shots" in table
    assert "* No swing type was noted" in table


@pytest.mark.parametrize(("count", "low"), [(9, True), (10, False)])
def test_overview_marks_low_counts(
    sessions: list[Session], count: int, low: bool
) -> None:
    shot = replace(sessions[0].shots[0], swing=SwingType.FULL)
    session = replace(sessions[0], shots=(shot,) * count)
    pdf = create_report([session], [session])
    assert (b"Helvetica-Oblique" in pdf) is low
    page = page_text(pdf)[0]
    assert ("fewer than 10 shots" in page) is low
    # Swings that were not used have no column, or note.
    assert "Club\nFull\n" in page
    assert "Half" not in page.split("Distance and consistency")[0]
    assert "No swing type was noted" not in page


def test_comparison(sessions: list[Session]) -> None:
    later = replace(sessions[0], date=date(2026, 1, 19))
    chosen = [*sessions, later]
    pages = page_text(create_report(chosen, compare=True))
    text = "\n".join(pages)
    assert "Session comparison, 5 January 2026 to 19 January 2026" in pages[0]
    assert "Sessions combined: 3, with " in pages[0]
    assert "Every shot from 5 Jan 2026, 12 Jan 2026, 19 Jan 2026, pooled" in pages[0]
    assert "All sessions" not in text
    assert "This session" not in text
    comparison = text.split("Comparison of 3 sessions")[1]
    assert "Used in only one session, so not compared: 9i full, " in comparison
    row = "\n5 Jan 2026\n2\n50.0\n10.0\n0\n19 Jan 2026\n2\n50.0\n10.0\n0\n"
    assert row in comparison


def test_comparison_can_be_followed_by_detail(sessions: list[Session]) -> None:
    text = "\n".join(page_text(create_report(sessions, sessions, compare=True)))
    parts = ("Sessions combined", "Comparison of 2", "This session, 5", "session, 12")
    places = [text.index(part) for part in parts]
    assert places == sorted(places)


def test_comparison_of_many_sessions_fits(sessions: list[Session]) -> None:
    start = date(2026, 1, 1)
    many = [replace(sessions[0], date=start + timedelta(days=day)) for day in range(60)]
    text = "\n".join(page_text(create_report(many, compare=True)))
    # Once in the table and once in the plot, for each club and swing.
    assert text.splitlines().count("1 Mar 2026") == 2 * len(compare_sessions(many))


def test_each_club_has_a_page_of_plots(sessions: list[Session]) -> None:
    pages = page_text(create_report(sessions, [sessions[1]], scatter_plots=True))
    plots = [page for page in pages if "every shot, by shot number" in page]
    assert ["9i:" in page for page in plots] == [True, False]
    for title in ("Flat carry", "Flat total", "Apex", "Launch angle", "Curve"):
        assert f"\n{title}" in plots[1]
    assert "Flat carry, range ball (m), no value for 1" in plots[1]


def test_metric_is_named_and_plotted(sessions: list[Session]) -> None:
    pages = page_text(
        create_report(sessions, [sessions[0]], DistanceMetric.CARRY_RANGE, True)
    )
    text = "\n".join(pages)
    assert "Distances are carry, range ball, in metres." in text
    assert "\nCarry, range ball\n" in text
    assert "\nCarry, range ball (m)\n" in text


def test_total_distance_is_not_repeated(sessions: list[Session]) -> None:
    metric = DistanceMetric.FLAT_TOTAL_RANGE
    pages = page_text(create_report(sessions[:1], [sessions[0]], metric))
    assert (
        "\n".join(pages).count("\nFlat total, range ball\n") == 2
    )  # one for each club


def test_scale_starts_at_zero_and_fits_every_value() -> None:
    assert scale_for([describe([5, 9]), describe([None]), describe([7, 30])]) == Scale(
        0, 30
    )
    assert scale_for([describe([-4, 2])]) == Scale(-4, 2)
    assert scale_for([describe([0])]) == Scale(0, 1)
    assert scale_for([describe([None])]) is None


def test_each_club_has_its_own_tables(sessions: list[Session]) -> None:
    text = "\n".join(page_text(create_report(sessions, [sessions[1]])))
    session = text.split("This session")[1].split("Mishits")[0]
    nine_iron, seven_iron = session.split("\n7i\n")
    assert "\n9i\n" in nine_iron
    for part in (nine_iron, seven_iron):
        for title in ("Flat carry", "Flat total", "Launch angle"):
            assert part.count(f"{title}, range ball") == 1


def test_every_simulated_session_makes_a_report() -> None:
    simulated = read_sessions(FIXTURES / "full bag")
    assert len(simulated) == 5
    for session in simulated:
        pages = page_text(create_report(simulated, [session]))
        [start] = [page for page in pages if "This session, " in page]
        assert "SIMULATED" in start


def test_single_session_is_not_repeated(sessions: list[Session]) -> None:
    pages = page_text(create_report(sessions[:1], [sessions[0]]))
    assert "This session, 5 January 2026" in pages[0]
    assert "All sessions" not in "\n".join(pages)


def test_long_tables_continue_with_their_headings(sessions: list[Session]) -> None:
    shots = tuple(
        replace(sessions[0].shots[0], club=f"Club {index}") for index in range(60)
    )
    session = replace(sessions[0], shots=shots)
    pages = page_text(create_report([session], [session]))
    tops = [page.split("\n", 1)[1] for page in pages]  # after the page number
    assert any(top.startswith("Club\nSwing\nCut-off") for top in tops)


def test_empty_session(sessions: list[Session]) -> None:
    session = replace(sessions[0], shots=())
    assert "No shots." in page_text(create_report([session], [session]))[0]


def test_markup_and_unsupported_characters_in_notes(sessions: list[Session]) -> None:
    session = replace(sessions[0], notes="<b>5\u00b0</b> & (low) \u685c")
    text = page_text(create_report([session], [session]))[0]
    assert "Notes: <b>5\u00b0</b> & (low)" in text.replace("\n", "")


@pytest.mark.parametrize("value", [0.0, None])
def test_plots_with_nothing_to_scale(
    sessions: list[Session], value: float | None
) -> None:
    shot = replace(
        sessions[0].shots[0],
        flat_carry_range_m=value,
        flat_total_range_m=value,
        apex_range_m=value,
        launch_angle_range_deg=value,
        curve=value,
    )
    session = replace(sessions[0], shots=(shot,))
    text = page_text(create_report([session], [session], scatter_plots=True))[-1]
    assert text.count("Nothing recorded") == (5 if value is None else 0)


def test_measurement_titles_stay_with_their_tables() -> None:
    session = read_session(FIXTURES / "full bag" / "shot_data 20260119.csv")
    titles = {"Flat carry", "Flat total", "Launch angle"}
    for page in page_text(create_report([session], [session])):
        lines = page.splitlines()
        for line, following in zip(lines, [*lines[1:], "end of page"], strict=True):
            if line in {f"{title}, range ball" for title in titles}:
                assert following == "Swing"
