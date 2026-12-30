# Clubrator
A toolset for analysing and visualising data from the inrange app for golf.

## Roadmap
Currently only implemented as a command line tool, the following are planned:
 - A native user interface for MacOS.
 - A native user interface for Linux.
 - A native user interface for Windows.

Possibly future apps include:
 - iOS; and
 - Android.

## Installation
Needs [Python](https://www.python.org/downloads/) 3.12 or later, git, and either
[pipx](https://pipx.pypa.io/) or [uv](https://docs.astral.sh/uv/). Install from GitHub with
one of these:

```sh
pipx install git+https://github.com/Tanglo/clubrator
uv tool install git+https://github.com/Tanglo/clubrator
```

Then check that it works:

```sh
clubrator --version
```

If the command is not found, run `pipx ensurepath` or `uv tool update-shell`, then open a new
terminal.

To update to the latest version, use `pipx upgrade clubrator` or
`uv tool upgrade clubrator`. To remove it, use `pipx uninstall clubrator` or
`uv tool uninstall clubrator`, which leave your database where it is.

To work on the source code, see [Development](#development).

## Session files
Inrange exports every session under the same name, so add the date to the end of
each filename as `YYYYMMDD`. For a second session on the same day, add a hypenated number, e.g. `-2` for the second session, `-3` for the third, etc:

```
shot_data 20261221.csv
shot_data 20261221-2.csv
shot_data 20261221-3.csv
```

### Swing types
Inrange does not record swing type. To split a session into swing types, create a notes file for the export:

```sh
clubrator notes "shot_data 20261221.csv"
```

This makes `shot_data 20261221.txt` beside the export, with instructions inside. Fill it in
with a text editor before importing the session. An existing notes file is never replaced.

Any shot not covered by a notes file is shown as "not recorded".

The swing types are up to you, such as `quarter`, `full` or `half punch`. There are none to
begin with. When an import finds new ones, it lists them, points out any that look like a
typing mistake, and asks before adding them:

```
New swing types:
  half   Shots: 40   In: 2026-12-21
  hlaf   Shots: 12   In: 2026-12-21   Did you mean 'half'?
Add them all? [y/N]
```

If you answer no, nothing is imported. Correct the notes file, then import again.

A swing type can have up to 20 characters: letters, numbers, spaces and `_ ' / . % + -`.
Capitals are ignored. Tables list swing types in the order they were added.

## Use
Import a folder of sessions or a single file, then summarise
everything stored:

```sh
clubrator import "path/to/sessions"
clubrator summary
clubrator summary --metric carry-premium
clubrator summary --min-distance 50
clubrator sessions
```

### Importing
`import` takes one `.csv`, or a folder of them. It does not look in subfolders.

Sessions are kept in `clubrator.db`, in a folder called `Clubrator` in your home folder. Use
`--database FILE` to choose another file. If the database file is missing, you are asked whether to
create a new one.

A session is identified by its date and number. After editing a notes file, import
that session again. If anything differs from the stored copy, you are warned and asked
before it is replaced. One answer covers every such session in the import, and new
sessions are added either way.

If the notes file is missing when you import a session again, the stored notes and swing
types are kept, and the import says so. Swing types are matched by shot number. To remove
stored notes, import the session with a blank notes file.

### Listing and removing sessions
```sh
clubrator sessions                                      # list the sessions stored
clubrator sessions --remove 20261221                    # remove one session
clubrator sessions --remove 20261207 20261214           # remove a list of sessions
clubrator sessions --remove 20261201..20261221          # remove a range of dates
```

You are asked before anything is removed. Only the database changes, so your exports and notes
files are kept, and can be imported again.

### Report
#### Creating a report
```sh
clubrator report                      # a summary report of all sessions combined
clubrator report --all-sessions       # the summary report, followed by a report on every session in the database
clubrator report --session 20261221   # a report on one session, use 20261221-2 for a report on the second
                                      # session that day
clubrator report --session 20261201..20261221          # compare all sessions from between a range of dates
clubrator report --session 20261207 20261214 20261221  # compare a list of specific sessions
clubrator report --session 20261201..20261221 --full-report  # the full report flag adds session comparision reports
clubrator report --session 20261221 --scatter-plot  #adds scatter plots of shot carry to the session reports
clubrator report --output "my report.pdf" #specifiy the filename for the report
```

This writes a PDF in the current folder. Unless `--output` is given, it is named after
the report:

| Report | Filename | Date |
|---|---|---|
| Default | `report summary 20261226.pdf` | When the report is run |
| `--all-sessions` | `report all sessions 20261226.pdf` | When the report is run |
| One session | `report 20261221.pdf` | The session being reported |
| Range | `comparison 20261201 to 20261221.pdf` | The specified range |
| List | `comparison 20261207, 20261214, 20261221.pdf` | The specified sessions |

A list too long for a filename is shortened, such as `comparison 30 sessions from 20260105
to 20261221.pdf`.

If the file already exists, you are asked before it is replaced.

#### Structure of a report
Every report starts with an overview: a table of the median and spread of distance, by
club and swing, then an explanation of the rest of the report.

A comparison starts with the chosen sessions combined, then has a table and box plots
of distance for each club and swing, with a row for each session.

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

Figures worked out from fewer than 10 shots are in italics in every table.   Mishits are frequently italicised becauset theire are often few of them.

### Options

| Option | Commands | Effect |
|---|---|---|
| `--database FILE` | `import`, `sessions`, `summary`, `report` | The database to use, in place of the usual one |
| `--remove YYYYMMDD ...` | `sessions` | Removes one session, or a range or list |
| `--metric METRIC` | `summary`, `report` | The distance to use, from the metrics list below |
| `--min-distance METRES` | `summary` | Leaves out shots shorter than this |
| `--session YYYYMMDD ...` | `report` | Reports on one session, or compares a range or list |
| `--all-sessions` | `report` | Adds a report on every session |
| `--full-report` | `report` | Adds a report on each session compared |
| `--scatter-plot` | `report` | Adds scatter plots to each session's report |
| `--output FILE` | `report` | Where to write the PDF |
| `--version` | none | Shows the version, without a command: `clubrator --version` |
| `--help`, `-h` | all | Lists the options of a command, such as `clubrator report --help` |

- `--session` and `--all-sessions` cannot be used together.
- `--full-report` needs `--session`.
- `--scatter-plot` needs a report on at least one session: a single `--session`,
  `--full-report` or `--all-sessions`.

#### Metrics

| Range ball, as hit | Inrange's conversion to a premium ball |
|---|---|
| `flat-carry-range` (the default) | `flat-carry-premium` |
| `carry-range` | `carry-premium` |
| `flat-total-range` | `flat-total-premium` |
| `total-range` | `total-premium` |

Flat distances are adjusted by the Inrange system to let sessions hit from different floors of a driving range be compared.

## Known limits
- Reports can only show Western European characters. Others appear as black squares.
- There is no command to rename, reorder or remove swing types.
- Strokes gained, launch direction, from centre, proximity to hole and target are in the some Inrange exports, but are not yet implemented.
- Only exports in metres and km/h are supported.

## Licence
Clubrator is licensed under the
[GNU General Public License](https://www.gnu.org/licenses/gpl-3.0.html), either version 3 or,
at your option, any later version. You may use, change
and share it, including commercially, but anything you distribute that is based on it must be
under the same licence, with its source code. It comes with no warranty. The full terms are in
[LICENSE](LICENSE).

## Development
The only runtime dependency is [ReportLab](https://pypi.org/project/reportlab/), which writes
the PDF reports. From a copy of the repo:

```sh
python3 --version                  # check this is 3.12 or later
python3 -m venv .venv
source .venv/bin/activate          # on Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install --editable . --group dev
```

This installs the `clubrator` command, plus pytest, Ruff, mypy and pdoc. Edits to the
source take effect without reinstalling, but run the last command again if `pyproject.toml`
changes.

### Code documentation
[docs/architecture.md](docs/architecture.md) explains how the parts fit together, the
database format and the reasons for the main decisions.

[pdoc](https://pdoc.dev/) builds web pages from the docstrings:

```sh
python -m pdoc --docformat google --output-directory docs \
  clubrator clubrator.cli clubrator.core clubrator.importers clubrator.storage \
  clubrator.report clubrator.report.practice clubrator.report.boxplot \
  clubrator.report.scatter clubrator.report.style
```

Open `docs/index.html` to read them. To see changes as you
edit, leave out `--output-directory docs`, which opens the pages in a browser and keeps
them up to date.

`clubrator` and `clubrator.report` are the public API. The report's modules are listed one
by one because pdoc leaves out anything a package does not make public.

Docstrings have an `Args` section for every parameter, and a `Raises` section for the
errors a caller should expect. A test checks that `Args` matches the parameters, but
nothing checks `Raises`.

Every Python file starts with the copyright notice, which a test also checks. Copy it from
another file when you add one.

### Checks
```sh
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy
```

The files in `tests/fixtures/` are simulated data. Other Inrange exports and reports are intended to be ignored by git to reduce the risk of contributors uploading their own exports to the repo.

The five sessions in `tests/fixtures/full bag/` are written by
`tests/simulate_sessions.py`, which gives the same files every time. After changing it, run
it again:

```sh
python tests/simulate_sessions.py
```
