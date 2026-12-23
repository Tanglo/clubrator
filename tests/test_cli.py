import shutil
from pathlib import Path

import pytest

from clubrator.cli.main import main

FIXTURES = str(Path(__file__).parent / "fixtures")


def test_summary_table(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["summary", FIXTURES, "--min-distance", "20"]) == 0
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
    assert main(["summary", str(tmp_path)]) == 1
    assert capsys.readouterr().err == (
        "clubrator: error: shot_data 20260105.txt: "
        "shot 3 is in both '1-3' and '3-end'\n"
    )


def test_metric_can_be_switched(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["summary", FIXTURES, "--metric", "carry-range"]) == 0
    assert "Metric: carry-range" in capsys.readouterr().out


def test_bad_path_is_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["summary", str(tmp_path / "gone 20260101.csv")]) == 1
    assert capsys.readouterr().err.startswith("clubrator: error:")


@pytest.mark.parametrize("option", [["--metric", "furlongs"], ["--min-distance", "-1"]])
def test_bad_option_is_rejected(option: list[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["summary", FIXTURES, *option])
    assert error.value.code == 2
