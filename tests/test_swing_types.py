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

"""Checks the look given to each swing type."""

from clubrator.report.style import swing_styles


def test_swing_type_keeps_its_style_as_others_are_added() -> None:
    before = swing_styles(["half", "full"])
    after = swing_styles(["half", "full", "punch"])
    assert {swing: after[swing] for swing in before} == before


def test_styles_do_not_repeat_until_there_are_many() -> None:
    styles = swing_styles([str(number) for number in range(56)])
    looks = {(s.colour.hexval(), s.shape) for s in styles.values()}
    assert len(looks) == 57  # with the one for a swing not recorded


def test_swing_not_recorded_comes_last() -> None:
    assert list(swing_styles(["half", "full"])) == ["half", "full", None]
