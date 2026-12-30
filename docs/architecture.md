# Architecture
How Clubrator is put together, and why. The [README](../README.md) covers setup and use,
and the docstrings cover each function.

Update this page when a module, the database format or one of the decisions changes.

## Modules
| Package | What it does | Depends on |
|---|---|---|
| `clubrator.core` | The data model and the analysis. No file access or printing | Standard library |
| `clubrator.importers` | Reads Inrange exports and notes files | `core` |
| `clubrator.storage` | Keeps sessions in a SQLite database | `core` |
| `clubrator.report` | Lays out the PDF report and draws its charts | `core`, ReportLab |
| `clubrator.cli` | The `clubrator` command: options, prompts and messages | All of the above |

Dependencies only point towards `core`. The importers, storage and report do not know about
each other, and nothing depends on the command line tool. Keep it that way: `core` is the
part most likely to be ported to a phone app.

The main modules are:

- `core/models.py`: `Shot`, `Session` and `DistanceMetric`.
- `core/summary.py`: medians and quartiles by club and swing.
- `core/analysis.py`: spread, mishits, curve, change through a session, and comparisons.
- `importers/inrange.py` and `importers/notes.py`: one for each kind of file. The
  blank notes file is `templates/session notes template.txt`, installed with the package.
- `storage/database.py`: creating, reading and changing the database.
- `report/practice.py`: the contents and layout of the report. `boxplot.py` and
  `scatter.py` draw the charts, and `style.py` has the colours they share and the look of
  each swing type.
- `cli/main.py`: everything the user types or sees in the terminal.

The public API is what `clubrator` and `clubrator.report` export. The report is separate so
that using the analysis does not load ReportLab.

## From import to report
```
export .csv + notes .txt
        |
        |  importers: read_session
        v
     Session  (a tuple of Shot)
        |
        |  storage: save_sessions
        v
   clubrator.db
        |
        |  storage: load_sessions
        v
  list of Session
        |
        +--  core: summarise_by_club  -->  table in the terminal
        |
        +--  report: create_report, using core.analysis  -->  PDF
```

1. `clubrator import` reads each export into a `Session`. A notes file beside it gives the
   session its notes and each listed shot its swing type.
2. The new sessions are compared with those stored. New ones are added, identical ones are
   left alone, and different ones are only replaced once the user agrees. If those to be
   saved have new swing types, the user is asked about them. Refusing imports nothing.
3. `clubrator summary` and `clubrator report` read every session from the database. They
   never read the exports. `report` then picks out the sessions asked for.
4. The analysis works on shots grouped by club and swing type. Nothing it works out is
   stored, so a change to the analysis applies to old sessions too.

`Session`, `Shot` and the results of the analysis cannot be changed once made. Functions
return new ones instead.

### Errors
The importers and storage raise `InrangeFormatError`, `NotesFormatError` and
`DatabaseError`, with messages meant for the user. `main` prints them, along with any
`OSError`, and returns 1. Other exceptions are bugs, and are left to show a traceback.

## Database
The command line tool keeps it in `Clubrator/clubrator.db` in the user's home folder, unless
told otherwise. The storage functions are always given a path.

The database is one SQLite file with three tables:

| Table | Columns |
|---|---|
| `sessions` | `id`, `date` (as `YYYY-MM-DD`), `sequence`, `notes` |
| `swing_types` | `position`, `name` |
| `shots` | `id`, `session_id`, then one column for each field of `Shot`, with the same name |

- A session is identified by its date and sequence, which must be unique together. The
  sequence is 1 unless the filename ends in a number, such as `-2`.
- Shots belong to a session, and are deleted with it.
- A missing value is `NULL`. The swing type is stored as text, such as `full`,
  and must be in `swing_types`.
- Swing types are listed by `position`, the order they were added, which also decides their
  colour and marker. `save_sessions` refuses one that was not added on purpose.
- The file's `application_id` marks it as Clubrator's, so other SQLite files are refused.
- The file's `user_version` is the version of the format, now 2. Any other version is
  refused, because there are no migrations yet.
- Each save is one transaction, so a failure leaves the database as it was.

## Decisions
| Decision | Reason |
|---|---|
| Python, with the command line tool and analysis first | They matter more than a phone app, which may come later. It should work offline, and is likely to be native |
| Only the standard library in `core`, `importers` and `storage` | Keeps them small and easy to port |
| ReportLab for the PDF | Better than maintaining our own PDF code |
| ReportLab loaded only when a report is written | It takes about half a second, which the other commands should not wait for |
| The database is in a visible folder in the home folder | It is the same from wherever the command is run, on every system, and easy to find and back up |
| Importing is a separate command | `summary` and `report` then only read sessions |
| No migrations yet | There is only one user, who can import everything again. Migrations are needed once others have databases |
| Every distance is stored | The metric can be chosen later, without importing again |
| Flat carry with the range ball is the default | It removes the effect of the floor hit from, so sessions can be compared |
| Swing types come from a notes file | Inrange does not record them |
| Players name their own swing types, and none are built in | Everyone practises differently, and nothing in the analysis depends on what they mean |
| New swing types are confirmed before they are added | A typing mistake would otherwise become a new swing type |
| Swing types have their own table | Their order and colours stay the same when sessions are replaced |
| A shot without a swing type is "not recorded" | Assuming it was full would mix swings without saying so |
| Importing again without a notes file keeps the stored notes | A missing file is more likely misplaced than meant to remove the notes |
| Columns that have always been empty are kept as text | Their format is not known until real values are seen |
| A mishit is more than 1.5 times the interquartile range below the lower quartile | It is a usual test for outliers, and adapts to each club and swing |
| Test files are made up | Real exports stay out of git |

The README lists the [known limits](../README.md#known-limits) that follow from some of
these.

## Making changes
**A new field of `Shot`:** add it to `Shot` and to the `shots` table in
`storage/database.py`, and read it in `importers/inrange.py`. Raise `_SCHEMA_VERSION`.
Existing databases then have to be replaced by importing everything again.

**A new metric:** add it to `DistanceMetric` and `Shot.distance`. The names have to end in
`-range` or `-premium`, because the report's wording is taken from them. Tests fail until it
is in the README.

**More looks for swing types:** add to `_COLOURS` or `_SHAPES` in `report/style.py`. Add to
the end, or existing swing types change their look. The two lengths should have no common
factor, so that the combinations take longest to repeat.

**A new kind of export:** add a reader to `importers` that returns a `Session`, and call it
from `_import` in `cli/main.py`. Nothing after that depends on where a session came from.
