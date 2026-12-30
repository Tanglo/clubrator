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

"""Checks that every Python file starts with the copyright notice."""

import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
# The years and names can differ between files, but not the rest.
COPYRIGHT = re.compile(r"^# Copyright \(C\) \d{4}(-\d{4})? \S.*$", re.MULTILINE)


def test_every_file_starts_with_the_notice() -> None:
    expected = _notice(Path(__file__))
    assert "GNU General Public License" in expected
    files = [
        f for folder in ("clubrator", "tests") for f in (ROOT / folder).rglob("*.py")
    ]
    assert len(files) > 1
    wrong = [str(f.relative_to(ROOT)) for f in sorted(files) if _notice(f) != expected]
    assert not wrong, f"copyright notice missing or different: {', '.join(wrong)}"


def _notice(file: Path) -> str:
    """The comments that start a file, without the years and names.

    Args:
        file: The Python file to read.
    """
    lines = []
    for line in file.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            break
        lines.append(line)
    return COPYRIGHT.sub("# Copyright", "\n".join(lines))
