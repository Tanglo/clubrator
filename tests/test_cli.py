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

import shutil
from datetime import date
from pathlib import Path

import pytest

from clubrator import (
    DistanceMetric,
    Session,
    create_database,
    load_sessions,
    load_swing_types,
    save_sessions,
)
from clubrator.cli.main import _default_database, main
from clubrator.importers.notes import create_notes

FIXTURES = str(Path(__file__).parent / "fixtures")
SWINGS = ["full", "half", "quarter"]


@pytest.fixture(autouse=True)
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Run each test in an empty folder, where any prompt fails the test."""

    def unexpected(prompt: str) -> str:
        raise AssertionError(f"unexpected prompt: {prompt}")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", unexpected)
    monkeypatch.setattr("clubrator.cli.main._today", lambda: date(2026, 3, 1))
    # Never the real database. Tests that need the usual place set the home folder.
    monkeypatch.setattr(
        "clubrator.cli.main._default_database", lambda: Path("clubrator.db")
    )
    return tmp_path


@pytest.fixture
def stored(folder: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """A default database holding the fixtures."""
    database = folder / "clubrator.db"
    create_database(database)
    save_sessions(database, [], SWINGS)
    assert main(["import", FIXTURES]) == 0
    capsys.readouterr()
    return database


def reply(monkeypatch: pytest.MonkeyPatch, answer: str) -> None:
    monkeypatch.setattr("builtins.input", lambda prompt: answer)


@pytest.mark.usefixtures("stored")
def test_summary_table(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["summary", "--min-distance", "20"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Sessions: 2   Shots: 9   Metric: flat-carry-range",
        "",
        "Club  Swing         Shots  Lower 25%   Median  Upper 25%",
        "9i    full              1     80.0 m   80.0 m     80.0 m",
        "9i    not recorded      2     45.0 m   50.0 m     55.0 m",
        "7i    half              1     40.0 m   40.0 m     40.0 m",
        "7i    quarter           1     20.0 m   20.0 m     20.0 m",
        "7i    not recorded      2     35.0 m   40.0 m     45.0 m",
        "",
        "Shots left out, under 20 m: 1",
        "Shots left out, no recorded distance: 1",
    ]


def test_notes_mistake_is_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copy(Path(FIXTURES) / "shot_data 20260105.csv", tmp_path)
    notes = tmp_path / "shot_data 20260105.txt"
    notes.write_text("[swings]\n1-3 = half\n3-end = full\n", encoding="utf-8")
    assert main(["import", str(tmp_path)]) == 1
    assert capsys.readouterr().err == (
        "clubrator: error: shot_data 20260105.txt: "
        "shot 3 is in both '1-3' and '3-end'\n"
    )


@pytest.mark.usefixtures("stored")
def test_metric_can_be_switched(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["summary", "--metric", "carry-range"]) == 0
    assert "Metric: carry-range" in capsys.readouterr().out


def test_bad_path_is_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["import", str(tmp_path / "gone 20260101.csv")]) == 1
    assert capsys.readouterr().err.startswith("clubrator: error:")


@pytest.mark.parametrize("option", [["--metric", "furlongs"], ["--min-distance", "-1"]])
def test_bad_option_is_rejected(option: list[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["summary", *option])
    assert error.value.code == 2


@pytest.mark.parametrize("command", [["summary"], ["import", FIXTURES]])
@pytest.mark.parametrize("answer", ["y", " YES "])
def test_missing_database_is_created_on_request(
    folder: Path, monkeypatch: pytest.MonkeyPatch, command: list[str], answer: str
) -> None:
    reply(monkeypatch, answer)
    assert main(command) == 0
    assert len(load_sessions(folder / "clubrator.db")) == (
        0 if len(command) == 1 else 2
    )


@pytest.mark.parametrize("answer", ["", "n", "what"])
def test_missing_database_is_not_created_otherwise(
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    answer: str,
) -> None:
    reply(monkeypatch, answer)
    assert main(["import", FIXTURES]) == 1
    assert capsys.readouterr().err == "clubrator: error: no database to use\n"
    assert list(folder.iterdir()) == []


def test_no_one_to_answer_the_prompt_means_no(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def closed(prompt: str) -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", closed)
    assert main(["summary"]) == 1
    assert list(folder.iterdir()) == []


def test_database_path_can_be_chosen(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = folder / "other place"
    other.mkdir()
    database = str(other / "50% #1?.db")
    create_database(database)
    save_sessions(database, [], SWINGS)
    assert main(["import", FIXTURES, "--database", database]) == 0
    assert main(["summary", "--database", database]) == 0
    assert "Sessions: 2" in capsys.readouterr().out
    assert not (folder / "clubrator.db").exists()


def test_usual_database_does_not_depend_on_the_folder(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = folder / "home"
    home.mkdir()
    # _default_database was imported before the fixture replaced it.
    monkeypatch.setattr("clubrator.cli.main._default_database", _default_database)
    monkeypatch.setattr(Path, "home", lambda: home)
    reply(monkeypatch, "y")
    assert main(["import", FIXTURES]) == 0
    assert len(load_sessions(home / "Clubrator" / "clubrator.db")) == 2
    elsewhere = folder / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    assert main(["sessions"]) == 0
    assert list(elsewhere.iterdir()) == []


def test_missing_folder_in_a_typed_path_is_not_created(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    reply(monkeypatch, "y")
    assert main(["summary", "--database", "typo/mine.db"]) == 1
    assert capsys.readouterr().err.startswith("clubrator: error:")
    assert list(folder.iterdir()) == []


def test_version(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("clubrator.cli.main.version", lambda name: "1.2.3")
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out == "clubrator 1.2.3\n"


def test_notes_file_is_created_once(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export = shutil.copy(Path(FIXTURES) / "shot_data 20260105.csv", folder)
    assert main(["notes", str(export)]) == 0
    notes = folder / "shot_data 20260105.txt"
    assert capsys.readouterr().out.startswith(f"Created {notes}\n")
    assert "[swings]" in notes.read_text(encoding="utf-8")

    notes.write_text("precious", encoding="utf-8")
    assert main(["notes", str(export)]) == 1
    assert capsys.readouterr().err.endswith("shot_data 20260105.txt already exists\n")
    assert notes.read_text(encoding="utf-8") == "precious"


def test_notes_need_an_export_with_a_date(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copy(Path(FIXTURES) / "shot_data 20260105.csv", folder / "shot_data.csv")
    assert main(["notes", "shot_data.csv"]) == 1
    assert "the filename must end with a date" in capsys.readouterr().err
    assert not (folder / "shot_data.txt").exists()


def test_sessions_are_listed(
    stored: Path, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export = folder / "shot_data 20260105-2.csv"
    shutil.copy(Path(FIXTURES) / "shot_data 20260105.csv", export)
    assert main(["import", str(export)]) == 0
    capsys.readouterr()
    assert main(["sessions"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Session     Shots  With swing type  Notes",
        "20260105        5                0",
        "20260105-2      5                0",
        "20260112        4                3  Ground floor, 50% effort = easy",
    ]


@pytest.mark.parametrize(("answer", "left"), [("y", [12]), ("", [5, 12])])
def test_sessions_are_removed_only_if_confirmed(
    stored: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    answer: str,
    left: list[int],
) -> None:
    reply(monkeypatch, answer)
    removed = main(["sessions", "--remove", "20260101..20260106"]) == 0
    assert removed is (answer == "y")
    output = capsys.readouterr()
    assert "To be removed:\n  2026-01-05   Shots: 5" in output.err
    assert output.out == ("Sessions removed: 1\n" if removed else "")
    assert [session.date.day for session in load_sessions(stored)] == left


def test_nothing_is_removed_if_a_session_is_not_stored(
    stored: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["sessions", "--remove", "20260105", "20260106"]) == 1
    assert "no session for 20260106. Stored: 2026-01-05" in capsys.readouterr().err
    assert len(load_sessions(stored)) == 2


def test_import_reports_what_changed(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    create_database("clubrator.db")
    save_sessions("clubrator.db", [], SWINGS)
    exports = folder / "exports"
    shutil.copytree(FIXTURES, exports)
    shutil.copy(exports / "shot_data 20260105.csv", exports / "a 20260112-2.csv")
    assert main(["import", str(exports)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Added:     2026-01-05   Shots: 5   With swing type: 0",
        "Added:     2026-01-12   Shots: 4   With swing type: 3",
        "Added:     2026-01-12 (2)   Shots: 5   With swing type: 0",
    ]

    notes = exports / "shot_data 20260105.txt"
    notes.write_text("[swings]\n1-end = full\n", encoding="utf-8")
    reply(monkeypatch, "y")
    assert main(["import", str(exports)]) == 0
    output = capsys.readouterr()
    assert output.err.splitlines() == [
        "Warning: already stored, with different contents:",
        "  2026-01-05",
        "    stored: Shots: 5   With swing type: 0",
        "    new:    Shots: 5   With swing type: 5",
    ]
    assert output.out.splitlines() == [
        "Replaced:  2026-01-05   Shots: 5   With swing type: 5",
        "Unchanged: 2026-01-12   Shots: 4   With swing type: 3",
        "Unchanged: 2026-01-12 (2)   Shots: 5   With swing type: 0",
    ]
    assert len(load_sessions("clubrator.db")) == 3


def test_stored_session_is_kept_unless_confirmed(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    create_database("clubrator.db")
    save_sessions("clubrator.db", [], SWINGS)
    exports = folder / "exports"
    shutil.copytree(FIXTURES, exports)
    assert main(["import", str(exports / "shot_data 20260112.csv")]) == 0
    before = load_sessions("clubrator.db")
    capsys.readouterr()

    notes = exports / "shot_data 20260112.txt"
    notes.write_text("[swings]\n1 = full\n", encoding="utf-8")
    reply(monkeypatch, "")
    assert main(["import", str(exports)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Added:     2026-01-05   Shots: 5   With swing type: 0",
        "Kept:      2026-01-12   Shots: 4   With swing type: 3",
    ]
    assert load_sessions("clubrator.db")[1:] == before


def test_stored_notes_are_kept_without_a_notes_file(
    stored: Path, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = load_sessions(stored)
    for name in ("shot_data 20260105.csv", "shot_data 20260112.csv"):
        shutil.copy(Path(FIXTURES) / name, folder)
    assert main(["import", str(folder)]) == 0  # nothing changes, so it does not ask
    # The first session has no stored notes to keep, so nothing is said about them.
    assert capsys.readouterr().out.splitlines() == [
        "Unchanged: 2026-01-05   Shots: 5   With swing type: 0",
        "Unchanged: 2026-01-12   Shots: 4   With swing type: 3"
        "   (no notes file, so the stored notes are kept)",
    ]
    assert load_sessions(stored) == before


@pytest.mark.parametrize("answer", ["y", "n"])
def test_stored_notes_are_kept_when_shots_are_replaced(
    stored: Path,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    answer: str,
) -> None:
    """The new export has lost shot 2, so the notes must follow the shot numbers."""
    [_, before] = load_sessions(stored)
    lines = (Path(FIXTURES) / "shot_data 20260112.csv").read_text("utf-8").splitlines()
    export = folder / "shot_data 20260112.csv"
    export.write_text("\n".join([*lines[:2], *lines[3:]]), encoding="utf-8")
    questions = []

    def respond(question: str) -> str:
        questions.append(question)
        return answer

    monkeypatch.setattr("builtins.input", respond)
    assert main(["import", str(export)]) == 0
    assert questions == ["Replace the stored copies, but keep their notes? [y/N] "]
    output = capsys.readouterr()
    remark = "   (no notes file, so the stored notes are kept)"
    assert f"new:    Shots: 3   With swing type: 2{remark}\n" in output.err
    [_, after] = load_sessions(stored)
    if answer == "n":
        assert output.out == "Kept:      2026-01-12   Shots: 4   With swing type: 3\n"
        assert after == before
        return
    assert output.out == (
        f"Replaced:  2026-01-12   Shots: 3   With swing type: 2{remark}\n"
    )
    assert after.notes == before.notes
    assert after.shots == (before.shots[0], *before.shots[2:])


def write_session(folder: Path, day: int, swings: str) -> Path:
    """An export of five shots, with a notes file."""
    export = folder / f"a 202601{day:02}.csv"
    shutil.copy(Path(FIXTURES) / "shot_data 20260105.csv", export)
    export.with_suffix(".txt").write_text(f"[swings]\n{swings}\n", encoding="utf-8")
    return export


def test_new_swing_types_are_added_once_confirmed(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    create_database("clubrator.db")
    save_sessions("clubrator.db", [], ["full"])
    write_session(folder, 1, "1 = Punch\n2-3 = half\n4 = ful")
    write_session(folder, 2, "1-2 = half\n3 = hlaf\n4-5 = full")
    questions = []

    def agree(question: str) -> str:
        questions.append(question)
        return "y"

    monkeypatch.setattr("builtins.input", agree)
    assert main(["import", str(folder)]) == 0
    assert questions == ["Add them all? [y/N] "]
    assert capsys.readouterr().err.splitlines() == [
        "New swing types:",
        "  punch   Shots: 1   In: 2026-01-01",
        "  half    Shots: 4   In: 2026-01-01 and 1 more",
        "  ful     Shots: 1   In: 2026-01-01   Did you mean 'full'?",
        "  hlaf    Shots: 1   In: 2026-01-02   Did you mean 'half'?",
    ]
    types = ["full", "punch", "half", "ful", "hlaf"]
    assert load_swing_types("clubrator.db") == types
    assert main(["import", str(folder)]) == 0
    assert len(questions) == 1


def test_nothing_is_imported_if_a_new_swing_type_is_refused(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    create_database("clubrator.db")
    write_session(folder, 1, "")
    write_session(folder, 2, "1-end = ful")
    reply(monkeypatch, "")
    assert main(["import", str(folder)]) == 1
    output = capsys.readouterr()
    assert "error: nothing imported. Correct the notes files" in output.err
    assert output.out == ""
    assert load_sessions("clubrator.db") == []
    assert load_swing_types("clubrator.db") == []


def test_swing_types_of_a_session_that_is_kept_are_not_added(
    stored: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    export = write_session(folder, 5, "1-end = punch")
    questions = []

    def refuse(question: str) -> str:
        questions.append(question)
        return "n"

    monkeypatch.setattr("builtins.input", refuse)
    assert main(["import", str(export)]) == 0
    assert questions == ["Replace the stored copies, including their notes? [y/N] "]
    assert load_swing_types(stored) == SWINGS


def test_blank_notes_file_removes_stored_notes(
    stored: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    export = shutil.copy(Path(FIXTURES) / "shot_data 20260112.csv", folder)
    create_notes(folder / "shot_data 20260112.csv")
    reply(monkeypatch, "y")
    assert main(["import", str(export)]) == 0
    [_, after] = load_sessions(stored)
    assert after.notes is None
    assert {shot.swing for shot in after.shots} == {None}


@pytest.mark.usefixtures("stored")
def test_importing_the_same_again_does_not_ask() -> None:
    assert main(["import", FIXTURES]) == 0


def test_two_files_for_one_session_are_rejected(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    create_database("clubrator.db")
    exports = folder / "exports"
    shutil.copytree(FIXTURES, exports)
    shutil.copy(exports / "shot_data 20260105.csv", exports / "copy 20260105.csv")
    assert main(["import", str(exports)]) == 1
    assert "more than one file for 2026-01-05" in capsys.readouterr().err
    assert load_sessions("clubrator.db") == []


def test_unusable_database_is_a_clean_error(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (folder / "clubrator.db").write_text("not a database, but long enough to look at")
    assert main(["summary"]) == 1
    assert capsys.readouterr().err.startswith("clubrator: error: clubrator.db: ")


@pytest.mark.usefixtures("stored")
def test_default_report_is_named_after_the_day_it_is_run(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["report"]) == 0
    report = folder / "report summary 20260301.pdf"
    assert report.read_bytes().startswith(b"%PDF-")
    assert capsys.readouterr().out == f"Report written to {report}\n"


@pytest.mark.usefixtures("stored")
def test_title_of_the_default_report_has_the_day_it_is_run(folder: Path) -> None:
    assert main(["report"]) == 0
    pdf = (folder / "report summary 20260301.pdf").read_bytes()
    assert b"/Title (Summary report, 1 March 2026)" in pdf


@pytest.mark.usefixtures("stored")
def test_title_of_all_sessions_matches_its_filename(folder: Path) -> None:
    assert main(["report", "--all-sessions"]) == 0
    pdf = (folder / "report all sessions 20260301.pdf").read_bytes()
    assert b"/Title (Practice report, all sessions, 1 March 2026)" in pdf


@pytest.mark.usefixtures("stored")
def test_report_session_and_output_can_be_chosen(folder: Path) -> None:
    assert main(["report", "--session", "20260105", "--output", "mine.pdf"]) == 0
    assert b"Practice report, 5 January 2026" in (folder / "mine.pdf").read_bytes()


@pytest.mark.usefixtures("stored")
@pytest.mark.parametrize(
    ("options", "sessions", "detailed", "compare", "name"),
    [
        ("", [5, 12], [], False, "report summary 20260301"),
        (
            "--all-sessions",
            [5, 12],
            [5, 12],
            False,
            "report all sessions 20260301",
        ),
        ("--session 20260105", [5], [5], False, "report 20260105"),
        ("--session 20260101..20260105", [5], [5], False, "report 20260105"),
        (
            "--session 20260105..20260112",
            [5, 12],
            [],
            True,
            "comparison 20260105 to 20260112",
        ),
        (
            "--session 20260112 20260105 20260101..20260106",
            [5, 12],
            [],
            True,
            "comparison 20260101 to 20260106, 20260105, 20260112",
        ),
        (
            "--session 20260105 20260112 --full-report",
            [5, 12],
            [5, 12],
            True,
            "comparison 20260105, 20260112",
        ),
    ],
)
def test_report_contents_can_be_chosen(
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    options: str,
    sessions: list[int],
    detailed: list[int],
    compare: bool,
    name: str,
) -> None:
    calls = []

    def record(
        everything: list[Session],
        chosen: list[Session],
        metric: DistanceMetric,
        plots: bool,
        compared: bool,
        label: str | None,
        title: str | None,
        swing_types: list[str],
    ) -> bytes:
        days = [[s.date.day for s in some] for some in (everything, chosen)]
        assert swing_types == SWINGS
        calls.append((*days, plots, compared))
        return b""

    monkeypatch.setattr("clubrator.report.create_report", record)
    assert main(["report", *options.split()]) == 0
    assert (folder / f"{name}.pdf").exists()
    if detailed:
        plots = [*options.split(), "--scatter-plot", "--output", "plots.pdf"]
        assert main(["report", *plots]) == 0
    expected = [
        (sessions, detailed, False, compare),
        (sessions, detailed, True, compare),
    ]
    assert calls == expected[: len(calls)]


@pytest.mark.usefixtures("stored")
@pytest.mark.parametrize(
    ("choices", "filename", "title"),
    [
        (
            "20260101..20260131",
            "20260101 to 20260131",
            "1 January 2026 to 31 January 2026",
        ),
        (
            "20260112 20260105 20260112-1",
            "20260105, 20260112",
            "5 January 2026, 12 January 2026",
        ),
        (
            "20260111..20260114 20260105",
            "20260105, 20260111 to 20260114",
            "5 January 2026, 11 January 2026 to 14 January 2026",
        ),
    ],
)
def test_title_of_a_comparison_matches_its_filename(
    folder: Path, choices: str, filename: str, title: str
) -> None:
    assert main(["report", "--session", *choices.split()]) == 0
    pdf = (folder / f"comparison {filename}.pdf").read_bytes()
    assert f"/Title (Session comparison, {title})".encode() in pdf


def test_second_session_of_a_day_is_named(stored: Path, folder: Path) -> None:
    export = folder / "shot_data 20260105-2.csv"
    shutil.copy(Path(FIXTURES) / "shot_data 20260105.csv", export)
    assert main(["import", str(export)]) == 0
    assert main(["report", "--session", "20260105", "20260105-2"]) == 0
    pdf = (folder / "comparison 20260105, 20260105-2.pdf").read_bytes()
    assert rb"/Title (Session comparison, 5 January 2026, 5 January 2026 \(2\))" in pdf


@pytest.mark.usefixtures("stored")
def test_name_of_a_long_list_is_shortened(folder: Path) -> None:
    choices = ["20260105", *(f"20260112..202602{day:02}" for day in range(1, 29))]
    assert main(["report", "--session", *choices]) == 0
    name = "comparison 2 sessions from 20260105 to 20260112.pdf"
    title = b"comparison, 2 sessions from 5 January 2026 to 12 January 2026)"
    assert title in (folder / name).read_bytes()


@pytest.mark.usefixtures("stored")
@pytest.mark.parametrize(
    ("options", "message"),
    [
        ("--scatter-plot", "--scatter-plot needs"),
        ("--session 20260105..20260112 --scatter-plot", "--scatter-plot needs"),
        ("--full-report", "use --all-sessions"),
        (
            "--session 20260105 20260105-2",
            "no session for 20260105-2. Stored: 2026-01-05, 2026-01-12\n",
        ),
        ("--session 20260201..20260301", "no session for 20260201..20260301."),
    ],
)
def test_report_that_cannot_be_made(
    folder: Path, capsys: pytest.CaptureFixture[str], options: str, message: str
) -> None:
    assert main(["report", *options.split()]) == 1
    assert message in capsys.readouterr().err
    assert not list(folder.glob("*.pdf"))


@pytest.mark.usefixtures("stored")
@pytest.mark.parametrize(
    "options",
    [
        "--session yesterday",
        "--session 20261332",
        "--session 20260105-",
        "--session 20260112..20260105",
        "--session 20260105..",
        "--session 20260105 --all-sessions",
    ],
)
def test_unclear_choice_of_sessions(options: str) -> None:
    with pytest.raises(SystemExit) as error:
        main(["report", *options.split()])
    assert error.value.code == 2


@pytest.mark.usefixtures("stored")
@pytest.mark.parametrize(("answer", "replaced"), [("n", False), ("y", True)])
def test_existing_report_is_replaced_only_if_confirmed(
    folder: Path, monkeypatch: pytest.MonkeyPatch, answer: str, replaced: bool
) -> None:
    report = folder / "report summary 20260301.pdf"
    report.write_text("precious")
    reply(monkeypatch, answer)
    assert main(["report"]) == (0 if replaced else 1)
    assert report.read_bytes().startswith(b"%PDF-") is replaced


def test_report_needs_a_session(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    create_database("clubrator.db")
    assert main(["report"]) == 1
    assert "No sessions stored yet" in capsys.readouterr().err
    assert not list(folder.glob("*.pdf"))
