# clubrator
A toolset for analysing and visualising data from the inrange app for golf.

## Setup
Needs Python 3.12 or later. There are no runtime dependencies.

```sh
python3 --version                  # check this is 3.12 or later
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --editable . --group dev
```

This installs the `clubrator` command, plus pytest, Ruff and mypy. Edits to the source
take effect without reinstalling.

## Session files
Inrange exports every session under the same name, so add the date to the end of
each filename as `YYYYMMDD`. For a second session on the same day, add `-2`:

```
shot_data 20261221.csv
shot_data 20261221-2.csv
```

### Swing types
Inrange does not record swing type. To split a session into quarter, half and full
swings, copy `templates/session notes template.txt` next to the export and give it the
same name, ending in `.txt`:

```
shot_data 20261221.csv
shot_data 20261221.txt
```

Any shot not covered by a notes file is shown as "not recorded".

## Use
With `.venv` active, give it a folder of sessions or a single file:

```sh
clubrator summary "path/to/sessions"
clubrator summary "path/to/sessions" --metric carry-premium
clubrator summary "path/to/sessions" --min-distance 50
```

The default metric is `flat-carry-range`. Flat distances let sessions hit from
different floors of a range be compared.

From Python:

```python
from clubrator import DistanceMetric, read_sessions, summarise_by_club

sessions = read_sessions("path/to/sessions")
shots = [shot for session in sessions for shot in session.shots]
for row in summarise_by_club(shots, metric=DistanceMetric.FLAT_CARRY_RANGE):
    print(row.club, row.swing, row.shots, row.median)
```

## Known limits
- Quarter, half and full are the only swing types.
- Strokes gained, launch direction, from centre, proximity to hole and target have
  been empty in every export seen so far. They are kept as unparsed text until their
  format is known.
- Only exports in metres and km/h are supported.

## Checks
```sh
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy
```

The files in `tests/fixtures/` are made up. Real exports are ignored by git.
