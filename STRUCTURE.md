# Structure

Federal law of Canada: the Acts in `acts/`, the regulations in `regulations/`, the Constitution Acts in `constitution/`,
and a few shared files. The folders follow the Justice Laws Website's own addresses: the Income Tax Act is
`acts/I-3.3/` here and `laws-lois.justice.gc.ca/eng/acts/I-3.3/` there; the Income Tax Regulations are
`regulations/C.R.C.,_c._945/` here and `/eng/regulations/C.R.C.,_c._945/` there.

## Top-level folders

- `acts/`: one folder per Act of Parliament, named by its consolidated number (`acts/A-1/`, `acts/C-46/`,
  `acts/I-3.3/`, `acts/P-8.6/`; 972 Acts).
- `regulations/`: one folder per regulation, named as the Justice Laws Website names it (4,900):
  - `regulations/C.R.C.,_c._945/` and so on: the Consolidated Regulations of Canada, by chapter (571);
  - `regulations/SOR-2000-1/` and so on: Statutory Orders and Regulations, by registration number (3,072);
  - `regulations/SI-2026-60/` and so on: Statutory Instruments, by registration number (1,257).
- `constitution/`: the Constitution Acts, 1867 to 1982 (`1867/`, `1982/`, `canada-act-1982/`, `royal-proclamation-1763/`),
  with the French text in `fr/`. See its `README.md`.
- `data/`: tables the tools read (`acts.csv`, `versions.json`, `xml-versions.json`, `law-titles.json`).
- `tools/`: the build, append, check and reading scripts (`on_date.py` reads a law on a given day).
- `vulnerabilities/`: drafting mistakes in the law as published, checked by hand (so far 35 unbalanced parentheses in
  the Income Tax Act and Regulations, 109 other faults in the official text and 28 references to repealed
  provisions); `visualisations/` holds only a `README.md`, nothing drawn yet.

Until 2026-12-17 every Act and regulation folder was at the top of the repository (`I-3.3/`, `SOR-2000-1/`). The commit
`Layout: Acts in acts/, regulations in regulations/` moved them, file for file, with no change to any text, so commits
and tags before it hold the old paths: `git log --follow acts/I-3.3/s-003.md` follows a file across the move, and
`tools/on_date.py` reads either layout.

## Inside a law folder

For example `acts/A-1/`, `regulations/C.R.C.,_c._10/` and `regulations/SOR-2000-1/` each hold:

- `README.md`: the law's provisions and how often each changed.
- `intro.md`: title, chapter, assent and long title.
- `s-001.md`, `s-003.01.md`, ...: one file per section, the whole part padded to three digits.
- `schedule-<n>.md` and `schedule-form-<n>.md`: schedules and forms (for example `acts/A-1/schedule-i.md`).
- `text.md` instead of section files, for a law the reader cannot split into sections.

## Top-level files

- `README.md`: what the repository is, the commands, the rules for crediting changes.
- `ACTS.md`: every Act and regulation held, its source, first and latest version day, version count and the day added.
- `laws.csv`: the amending laws with their assent and in-force dates.
- `corpus.json`: describes the corpus for tools that read several Lexifina law repositories.
- `REPRODUCE.md`: how the history was built, the checks and the decisions made by hand.
- `LICENSE`: CC0 for the history, messages, tables and tools.

## How commits are dated

Each commit is the day a change took effect, at noon in Ottawa, with the `In-force:` trailer giving the day exactly.
The history only grows: each batch of laws is added on top of the last, so commit order across laws is not date order.
Read one law with `git log -- acts/<number> <number>` (both paths, for the commits before the move) or
`python tools/on_date.py <date> <law> [section]`.
