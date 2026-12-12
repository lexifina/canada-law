# Structure

Federal law of Canada, one folder per law at the repository root, plus a few shared files.

## Root folders

- `A-0.6/`, `C-46/`, `P-8.6/` and so on: one folder per Act, named by its consolidated number (972 Acts).
- `C.R.C.,_c._10/`, `C.R.C.,_c._100/` and so on: one folder per regulation in the Consolidated Regulations of Canada,
  named by its chapter (571).
- `SOR-2000-1/` and so on: one folder per Statutory Regulation, named by its registration number.
- `SI-2026-60/` and so on: one folder per Statutory Instrument.
- `constitution/`: the Constitution Acts, 1867 to 1982 (`1867/`, `1982/`, `canada-act-1982/`, `royal-proclamation-1763/`),
  with the French text in `fr/`. See its `README.md`.
- `data/`: tables the tools read (`acts.csv`, `versions.json`, `xml-versions.json`, `law-titles.json`).
- `tools/`: the build, append, check and reading scripts (`on_date.py` reads a law on a given day).
- `vulnerabilities/` and `visualisations/`: each holds only a `README.md`; nothing has been run or drawn yet.

## Inside a law folder

For example `A-1/`, `C.R.C.,_c._10/` and `SOR-2000-1/` each hold:

- `README.md`: the law's provisions and how often each changed.
- `intro.md`: title, chapter, assent and long title.
- `s-001.md`, `s-003.01.md`, ...: one file per section, the whole part padded to three digits.
- `schedule-<n>.md` and `schedule-form-<n>.md`: schedules and forms (for example `A-1/schedule-i.md`).
- `text.md` instead of section files, for a law the reader cannot split into sections.

## Root files

- `README.md`: what the repository is, the commands, the rules for crediting changes.
- `ACTS.md`: every Act and regulation held, its source, first and latest version day, version count and the day added.
- `laws.csv`: the amending laws with their assent and in-force dates.
- `corpus.json`: describes the corpus for tools that read several Lexifina law repositories.
- `REPRODUCE.md`: how the history was built, the checks and the decisions made by hand.
- `LICENSE`: CC0 for the history, messages, tables and tools.

## How commits are dated

Each commit is the day a change took effect, at noon in Ottawa, with the `In-force:` trailer giving the day exactly.
The history only grows: each batch of laws is added on top of the last, so commit order across laws is not date order.
Read one law with `git log -- <folder>` or `python tools/on_date.py <date> <law> [section]`.
