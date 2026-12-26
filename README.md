# clubrator
A toolset for analysing and visualising data from the inrange app for golf.

## Setup
Needs Python 3.12 or later. The only runtime dependency is
[ReportLab](https://pypi.org/project/reportlab/), which writes the PDF reports.

```sh
python3 --version                  # check this is 3.12 or later
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --editable . --group dev
```

This installs the `clubrator` command, plus pytest, Ruff, mypy and pdoc. Edits to the
source take effect without reinstalling, but run the last command again if the
dependencies in `pyproject.toml` change.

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
With `.venv` active, import a folder of sessions or a single file, then summarise
everything stored:

```sh
clubrator import "path/to/sessions"
clubrator summary
clubrator summary --metric carry-premium
clubrator summary --min-distance 50
```

### Options

| Option | Commands | Effect |
|---|---|---|
| `--database FILE` | all | The database to use, in place of `clubrator.db` |
| `--metric METRIC` | `summary`, `report` | The distance to use, from the list below |
| `--min-distance METRES` | `summary` | Leaves out shots shorter than this |
| `--session YYYYMMDD ...` | `report` | Reports on one session, or compares a range or list |
| `--all-sessions` | `report` | Adds a report on every session |
| `--full-report` | `report` | Adds a report on each session compared |
| `--scatter-plot` | `report` | Adds scatter plots to each session's report |
| `--output FILE` | `report` | Where to write the PDF |
| `--help`, `-h` | all | Lists the options of a command, such as `clubrator report --help` |

- `--session` and `--all-sessions` cannot be used together.
- `--full-report` needs `--session`.
- `--scatter-plot` needs a report on at least one session: a single `--session`,
  `--full-report` or `--all-sessions`.

The metrics are:

| Range ball, as hit | Inrange's conversion to a premium ball |
|---|---|
| `flat-carry-range` (the default) | `flat-carry-premium` |
| `carry-range` | `carry-premium` |
| `flat-total-range` | `flat-total-premium` |
| `total-range` | `total-premium` |

Flat distances let sessions hit from different floors of a range be compared.

### Importing
`import` takes one `.csv`, or a folder of them. It does not look in subfolders.

Sessions are kept in `clubrator.db` in the current folder. Use `--database FILE` with
any command to choose another file. If the file is missing, you are asked whether to
create a blank one.

A session is identified by its date and number. After editing a notes file, import
that session again. If anything differs from the stored copy, you are warned and asked
before it is replaced. One answer covers every such session in the import, and new
sessions are added either way.

If the notes file is missing when you import a session again, the stored notes and swing
types are kept, and the import says so. Swing types are matched by shot number. To remove
stored notes, import the session with a blank copy of the template beside it.

### Report
```sh
clubrator report                      # all sessions combined
clubrator report --all-sessions       # then a report on every session
clubrator report --session 20261221   # one session, or 20261221-2 for a second
                                      # session that day
clubrator report --session 20261201..20261221          # compare a range of dates
clubrator report --session 20261207 20261214 20261221  # compare a list
clubrator report --session 20261201..20261221 --full-report  # with a report on each
clubrator report --session 20261221 --scatter-plot
clubrator report --output "my report.pdf"
```

This writes a PDF in the current folder. Unless `--output` is given, it is named after
the report:

| Report | Filename | Date |
|---|---|---|
| Default | `report summary 20261226.pdf` | The day it is run |
| `--all-sessions` | `report all sessions 20261226.pdf` | The day it is run |
| One session | `report 20261221.pdf` | The session |
| Range | `comparison 20261201 to 20261221.pdf` | The range given |
| List | `comparison 20261207, 20261214, 20261221.pdf` | The sessions given |

A list too long for a filename is shortened, such as `comparison 30 sessions from 20260105
to 20261221.pdf`. If the file already exists, you are asked before it is replaced.

The title inside each report gives the same dates as its filename in the table. A range
includes both of its dates. Ranges and single sessions can be mixed in one list. If only
one session matches, the report is the same as for a single session.

A comparison starts with the chosen sessions combined, then has a table and box plots
of distance for each club and swing, with a row for each session.

Every report starts with an overview: a table of the median and spread of distance, by
club and swing, then an explanation of the rest of the report.

The combined sessions, and each session reported on, then have a chapter for each club,
starting on a new page. Each chapter covers:

- **Distance and consistency:** the median, quartiles and spread of flat carry, flat
  total and launch angle, each with box plots. The scales are the same for every club.
- **Mishits:** shots more than 1.5 times the interquartile range below the lower
  quartile for the same club and swing.
- **Change through the session:** median of the first, middle and last third of shots.
  Only in the reports on each session.
- **Curve:** share of shots curving left, straight and right.
- **Scatter plots:** flat carry, flat total, apex, launch angle and curve by shot number,
  on a page of their own. Only in the reports on each session, with `--scatter-plot`.

Figures worked out from fewer than 10 shots are in italics in every table, because they
are unreliable. What counts is the shots behind each figure, so the median of three
mishits is in italics even when the club has many shots.

`--metric` changes the distance used throughout, in place of flat carry. Flat total,
apex and launch angle are always for the range ball.

From Python:

```python
from clubrator import DistanceMetric, load_sessions, summarise_by_club

sessions = load_sessions("clubrator.db")
shots = [shot for session in sessions for shot in session.shots]
for row in summarise_by_club(shots, metric=DistanceMetric.FLAT_CARRY_RANGE):
    print(row.club, row.swing, row.shots, row.median)
```

`analyse_by_club`, `compare_sessions`, `describe` and `medians_by_third` give the numbers
behind the report, and `create_report`, from `clubrator.report`, returns the PDF as
bytes. `read_sessions` reads exports directly. `create_database` and `save_sessions`
write a database.

## Known limits
- A wide spread hides mishits: the cut-off falls so low that no shot can be below it.
- Reports can only show Western European characters. Others appear as black squares.
- There is no command to remove a session from the database.
- Kept swing types are matched by shot number. If a session is replaced by an export
  whose shots are numbered differently, some could get the wrong swing type.
- Quarter, half and full are the only swing types.
- Strokes gained, launch direction, from centre, proximity to hole and target have
  been empty in every export seen so far. They are kept as unparsed text until their
  format is known.
- Only exports in metres and km/h are supported.

## Code documentation
[docs/architecture.md](docs/architecture.md) explains how the parts fit together, the
database format and the reasons for the main decisions.

[pdoc](https://pdoc.dev/) builds web pages from the docstrings:

```sh
python -m pdoc --docformat google --output-directory html \
  clubrator clubrator.cli clubrator.core clubrator.importers clubrator.storage \
  clubrator.report clubrator.report.practice clubrator.report.boxplot \
  clubrator.report.scatter clubrator.report.style
```

Open `html/index.html` to read them. The folder is ignored by git. To see changes as you
edit, leave out `--output-directory html`, which opens the pages in a browser and keeps
them up to date.

`clubrator` and `clubrator.report` are the public API. The report's modules are listed one
by one because pdoc leaves out anything a package does not make public.

Docstrings have an `Args` section for every parameter, and a `Raises` section for the
errors a caller should expect. A test checks that `Args` matches the parameters, but
nothing checks `Raises`.

## Checks
```sh
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy
```

The files in `tests/fixtures/` are made up. Real exports are ignored by git.

The five sessions in `tests/fixtures/full bag/` are written by
`tests/simulate_sessions.py`, which gives the same files every time. After changing it, run
it again:

```sh
python tests/simulate_sessions.py
```
