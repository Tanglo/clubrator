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

"""Analyse shot data exported from the Inrange golf app."""

from clubrator.core.analysis import (
    ClubAnalysis,
    CurveTendency,
    Distribution,
    Mishits,
    SessionComparison,
    analyse_by_club,
    compare_sessions,
    describe,
    medians_by_third,
)
from clubrator.core.models import DistanceMetric, Session, Shot
from clubrator.core.summary import ClubSummary, summarise_by_club
from clubrator.importers.inrange import InrangeFormatError, read_session, read_sessions
from clubrator.importers.notes import NotesFormatError
from clubrator.storage.database import (
    DatabaseError,
    create_database,
    load_sessions,
    load_swing_types,
    remove_sessions,
    save_sessions,
)

__all__ = [
    "ClubAnalysis",
    "ClubSummary",
    "CurveTendency",
    "DatabaseError",
    "DistanceMetric",
    "Distribution",
    "InrangeFormatError",
    "Mishits",
    "NotesFormatError",
    "Session",
    "SessionComparison",
    "Shot",
    "analyse_by_club",
    "compare_sessions",
    "create_database",
    "describe",
    "load_sessions",
    "load_swing_types",
    "medians_by_third",
    "read_session",
    "read_sessions",
    "remove_sessions",
    "save_sessions",
    "summarise_by_club",
]
