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

"""Checks that the README's tables match the flags and metrics in the code."""

import argparse
import re
from pathlib import Path

from clubrator import DistanceMetric
from clubrator.cli.main import _build_parser

README = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")


def test_options_table_matches_the_commands() -> None:
    commands = _commands()
    actual: dict[str, set[str]] = {}
    for name, parser in commands.items():
        for flag in _flags(parser):
            actual.setdefault(flag, set()).add(name)

    documented: dict[str, set[str]] = {}
    for option, used_by, *_ in _table("| Option | Commands |"):
        names = set(commands) if used_by == "all" else set(_quoted(used_by))
        for flag in _quoted(option):
            documented[flag.split()[0]] = names

    # Flags that come before the command, such as --version, are checked below.
    assert {flag: names for flag, names in documented.items() if names} == actual


def test_every_flag_before_the_command_is_in_the_options_table() -> None:
    # Such as `clubrator --help`. The table does not say which flags these are.
    rows = _table("| Option | Commands |")
    documented = {flag.split()[0] for option, *_ in rows for flag in _quoted(option)}
    assert _flags(_build_parser()) <= documented


def test_metrics_table_matches_the_metrics() -> None:
    rows = _table("| Range ball, as hit |")
    documented = {metric for row in rows for cell in row for metric in _quoted(cell)}
    assert documented == {metric.value for metric in DistanceMetric}


def _table(heading: str) -> list[list[str]]:
    """The cells of each row of the README table whose heading row starts this way."""
    lines = README.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith(heading)]
    assert len(starts) == 1, f"expected one README table starting {heading!r}"
    rows = []
    for line in lines[starts[0] + 2 :]:
        if not line.startswith("|"):
            break
        rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows


def _quoted(cell: str) -> list[str]:
    return re.findall(r"`([^`]+)`", cell)


# argparse has no public way to list flags or commands, so these use private parts.
def _flags(parser: argparse.ArgumentParser) -> set[str]:
    return {flag for action in parser._actions for flag in action.option_strings}


def _commands() -> dict[str, argparse.ArgumentParser]:
    for action in _build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    raise AssertionError("the parser has no commands")
