import base64
import re
import zlib
from dataclasses import replace
from pathlib import Path

import pytest

from clubrator import (
    DistanceMetric,
    Session,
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


def test_report_covers_the_session_then_everything(sessions: list[Session]) -> None:
    text = "\n".join(page_text(create_report(sessions, sessions[1])))
    assert "Practice report, 12 January 2026" in text
    assert "Notes: Ground floor, 50% effort = easy" in text
    session, everything = text.split("All sessions: 2, with 9 shots")
    assert "This session: 4 shots" in session
    assert "Change through the session" in session
    assert "Change through the session" not in everything
    for part in (session, everything):
        assert "Flat carry, range ball, no value for 1\n" in part
        assert "Flat total, range ball, no value for 1\n" in part
        assert "Launch angle, range ball\n" in part


def test_each_club_has_a_page_of_plots(sessions: list[Session]) -> None:
    pages = page_text(create_report(sessions, sessions[1]))
    plots = [page for page in pages if "every shot, by shot number" in page]
    assert ["9i:" in page for page in plots] == [True, False]
    for title in ("Flat carry", "Flat total", "Apex", "Launch angle", "Curve"):
        assert f"\n{title}" in plots[1]
    assert "Flat carry, range ball (m), no value for 1" in plots[1]


def test_metric_is_named_and_plotted(sessions: list[Session]) -> None:
    pages = page_text(create_report(sessions, sessions[0], DistanceMetric.CARRY_RANGE))
    text = "\n".join(pages)
    assert "Distances are carry, range ball, in metres." in text
    assert "\nCarry, range ball\n" in text
    assert "\nCarry, range ball (m)\n" in text


def test_total_distance_is_not_repeated(sessions: list[Session]) -> None:
    metric = DistanceMetric.FLAT_TOTAL_RANGE
    pages = page_text(create_report(sessions[:1], sessions[0], metric))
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
    text = "\n".join(page_text(create_report(sessions, sessions[1])))
    session = text.split("Mishits")[0]
    nine_iron, seven_iron = session.split("\n7i\n")
    assert "\n9i\n" in nine_iron
    for part in (nine_iron, seven_iron):
        for title in ("Flat carry", "Flat total", "Launch angle"):
            assert part.count(f"{title}, range ball") == 1


def test_every_simulated_session_makes_a_report() -> None:
    simulated = read_sessions(FIXTURES / "full bag")
    assert len(simulated) == 5
    for session in simulated:
        assert "SIMULATED" in page_text(create_report(simulated, session))[0]


def test_single_session_is_not_repeated(sessions: list[Session]) -> None:
    pages = page_text(create_report(sessions[:1], sessions[0]))
    assert "Only one session is stored" in pages[-1]


def test_long_tables_continue_with_their_headings(sessions: list[Session]) -> None:
    shots = tuple(
        replace(sessions[0].shots[0], club=f"Club {index}") for index in range(60)
    )
    session = replace(sessions[0], shots=shots)
    pages = page_text(create_report([session], session))
    tops = [page.split("\n", 1)[1] for page in pages]  # after the page number
    assert any(top.startswith("Club\nSwing\nCut-off") for top in tops)


def test_empty_session(sessions: list[Session]) -> None:
    session = replace(sessions[0], shots=())
    assert "No shots." in page_text(create_report([session], session))[0]


def test_markup_and_unsupported_characters_in_notes(sessions: list[Session]) -> None:
    session = replace(sessions[0], notes="<b>5\u00b0</b> & (low) \u685c")
    text = page_text(create_report([session], session))[0]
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
    text = page_text(create_report([session], session))[1]
    assert text.count("Nothing recorded") == (5 if value is None else 0)


def test_measurement_titles_stay_with_their_tables() -> None:
    session = read_session(FIXTURES / "full bag" / "shot_data 20260119.csv")
    titles = {"Flat carry", "Flat total", "Launch angle"}
    for page in page_text(create_report([session], session)):
        lines = page.splitlines()
        for line, following in zip(lines, [*lines[1:], "end of page"], strict=True):
            if line in {f"{title}, range ball" for title in titles}:
                assert following == "Swing"
