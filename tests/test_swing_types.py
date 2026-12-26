"""Checks that every swing type is everywhere it is needed. Mypy cannot tell."""

import re
from collections.abc import Collection
from pathlib import Path

import pytest

from clubrator import SwingType
from clubrator.core.summary import SWING_ORDER
from clubrator.report.scatter import _SWING_SHAPES
from clubrator.report.style import SWING_COLOURS

TEMPLATE = Path(__file__).parent.parent / "templates" / "session notes template.txt"


@pytest.mark.parametrize(
    "swings",
    [
        pytest.param(SWING_ORDER, id="SWING_ORDER"),
        pytest.param(SWING_COLOURS, id="SWING_COLOURS"),
        pytest.param(_SWING_SHAPES, id="_SWING_SHAPES"),
    ],
)
def test_every_swing_type_is_included_once(
    swings: Collection[SwingType | None],
) -> None:
    # None is a swing that was not recorded.
    assert set(swings) == {*SwingType, None}
    assert len(swings) == len(set(swings))


def test_every_swing_type_is_in_the_notes_template() -> None:
    words = set(re.findall(r"[\w-]+", TEMPLATE.read_text(encoding="utf-8")))
    assert {swing.value for swing in SwingType} <= words
