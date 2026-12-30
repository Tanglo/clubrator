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

"""Writes the simulated sessions in tests/fixtures/full bag/.

Run it from the project folder with: python tests/simulate_sessions.py

Nothing here comes from a real export. The clubs are given rough distances for a club
golfer, and each shot is varied at random around them. A fixed seed gives the same files
every time.
"""

import csv
import random
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(__file__).parent / "fixtures" / "full bag"
MISSING = "--"


@dataclass(frozen=True)
class Club:
    """A typical full swing, with distances in metres."""

    name: str
    carry: float
    roll: float
    ball_speed_kph: float
    launch_deg: float
    apex: float


BAG = [
    Club("Driver", 180, 22, 212, 13, 23),
    Club("3 Wood", 167, 18, 200, 13, 22),
    Club("3 Hybrid", 154, 14, 188, 15, 22),
    Club("4i", 145, 12, 181, 15, 21),
    Club("5i", 137, 10, 175, 17, 21),
    Club("6i", 129, 9, 168, 18, 22),
    Club("7i", 120, 8, 161, 20, 22),
    Club("8i", 111, 6, 153, 22, 22),
    Club("9i", 101, 5, 144, 25, 22),
    Club("Pitching Wedge", 91, 4, 135, 28, 22),
    Club("Gap Wedge", 81, 3, 126, 30, 20),
    Club("Sand Wedge", 69, 2, 115, 32, 18),
    Club("Lob Wedge", 56, 2, 103, 35, 16),
]
IRONS = BAG[3:9]
WEDGES = BAG[9:]

# The share of full carry, ball speed and launch angle for each length of swing.
SWINGS = {
    "full": (1.0, 1.0, 1.0),
    "half": (0.62, 0.79, 0.9),
    "quarter": (0.3, 0.56, 0.8),
}

type Block = tuple[Club, str | None, int]


@dataclass(frozen=True)
class Plan:
    """What was practised. A swing of None is left out of the notes."""

    date: str
    notes: str
    blocks: list[Block]
    height: float  # of the floor hit from, added to distances that are not flat
    form: float  # below 1 is a poor day


def plans(rng: random.Random) -> Iterator[Plan]:
    everything: list[Block] = [
        (club, swing, rng.randint(4, 8))
        for club in BAG
        for swing in ("quarter", "half", "full", None)
    ]
    rng.shuffle(everything)
    yield Plan("20260119", "Every club with every swing", everything, 6, 0.95)

    short: list[Block] = [
        (club, swing, 12)
        for club in reversed([BAG[8], *WEDGES])
        for swing in ("quarter", "half", "full")
    ]
    yield Plan("20260126", "Short game", short, 3, 0.97)

    through: list[Block] = [(club, "full", 10) for club in reversed(BAG)]
    yield Plan("20260202", "Full swings through the bag", through, 6, 1.0)

    long: list[Block] = [(club, "half", 8) for club in IRONS]
    long += [(club, "full", 14) for club in reversed(BAG[:7])]
    yield Plan("20260209", "Half swings, then long clubs", long, 3, 0.99)

    mixed: list[Block] = [
        (rng.choice(BAG), rng.choice(["full", "full", "full", "half", None]), 1)
        for _ in range(110)
    ]
    yield Plan("20260216", "A random club for every shot", mixed, 6, 1.03)


def simulate_shot(
    rng: random.Random, club: Club, swing: str | None, plan: Plan
) -> dict[str, str]:
    carry_share, speed_share, launch_share = SWINGS[swing or rng.choice([*SWINGS])]
    effort = rng.gauss(plan.form, 0.04 if carry_share == 1 else 0.07)
    # Most strikes are close to clean, and about one in twelve is a mishit.
    strike = rng.uniform(0.15, 0.6) if rng.random() < 0.08 else rng.uniform(0.88, 1)

    carry = club.carry * carry_share * effort**1.5 * strike
    # A swing that flies less far lands lower and rolls more.
    roll = club.roll + rng.uniform(0.1, 0.25) * max(club.carry - carry, 0)
    speed = club.ball_speed_kph * speed_share * effort * (0.6 + 0.4 * strike)
    launch = club.launch_deg * launch_share * (0.4 + 0.6 * strike) + rng.gauss(0, 1.5)
    launch = max(launch, 1)
    apex = club.apex * (carry / club.carry) ** 1.3
    curve = round(rng.gauss(0.3, 0.4 + carry / 70))

    row = {
        "Apex (m)": f"{apex:.0f}",
        "Apex (m) Premium": f"{apex * 1.04:.0f}",
        "Ball Speed (kph)": f"{speed:.0f}",
        "Ball Speed (kph) Premium": f"{speed * 1.015:.0f}",
        "Launch Angle (deg)": f"{launch:.0f}°",
        "Launch Angle (deg) Premium": f"{launch + 0.4:.0f}°",
        "Curve": f"{abs(curve)}{'L' if curve < 0 else 'R' if curve > 0 else ''}",
    }
    lost = rng.random() < 0.01  # now and then a shot has no distances
    for name, flat in (("Carry", carry), ("Total", carry + roll)):
        for ball, factor in (("Range", 1.0), ("Premium", 1.03)):
            for column, distance in (
                (f"{name} Dist. {ball} (m)", flat * factor + plan.height),
                (f"Flat {name} Dist. {ball} (m)", flat * factor),
            ):
                row[column] = MISSING if lost else f"{distance:.1f}"
    return row


def write_session(rng: random.Random, plan: Plan, columns: list[str]) -> None:
    rows: list[dict[str, str]] = []
    swings = []
    for club, swing, count in plan.blocks:
        first = len(rows) + 1
        for number in range(first, first + count):
            shot = simulate_shot(rng, club, swing, plan)
            rows.append({"Shot #": str(number), "Club": club.name, **shot})
        if swing is not None:
            block = str(first) if count == 1 else f"{first}-{first + count - 1}"
            swings.append(f"{block} = {swing}")

    path = FOLDER / f"shot_data {plan.date}.csv"
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, columns, restval=MISSING, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    path.with_suffix(".txt").write_text(
        "# Written by tests/simulate_sessions.py\n"
        f"[session]\nnotes = SIMULATED. {plan.notes}.\n\n"
        "[swings]\n" + "\n".join(swings) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    example = FOLDER.parent / "shot_data 20260105.csv"
    with example.open(encoding="utf-8", newline="") as file:
        columns = next(csv.reader(file))
    FOLDER.mkdir(exist_ok=True)
    rng = random.Random(1)
    for plan in plans(rng):
        write_session(rng, plan, columns)


if __name__ == "__main__":
    main()
