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

"""Checks that docstrings match the functions they describe."""

import ast
import re
from pathlib import Path

PACKAGE = Path(__file__).parent.parent / "clubrator"


def test_args_match_the_parameters() -> None:
    """Every docstring lists each parameter once, in order. Raises is not checked."""
    problems = []
    checked = 0
    for file in sorted(PACKAGE.rglob("*.py")):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            docstring = ast.get_docstring(node)
            if docstring is None:
                continue
            checked += 1
            parameters, documented = _parameters(node), _documented(docstring)
            if documented != parameters:
                problems.append(
                    f"{file.relative_to(PACKAGE.parent)}, {node.name}: "
                    f"Args has {documented}, but the parameters are {parameters}"
                )
    assert checked, "no docstrings found"
    assert not problems, "\n".join(problems)


def _parameters(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    a = function.args
    named = [*a.posonlyargs, *a.args, a.vararg, *a.kwonlyargs, a.kwarg]
    names = [arg.arg for arg in named if arg is not None]
    return [name for name in names if name not in ("self", "cls")]


def _documented(docstring: str) -> list[str]:
    """The names in the Args section, which ends at the next line without an indent.

    Args:
        docstring: The docstring, without the indent of its function.
    """
    section = re.search(r"^Args:\n((?:    .*\n?|\n)*)", docstring, re.MULTILINE)
    return re.findall(r"^    (\w+):", section[1], re.MULTILINE) if section else []
