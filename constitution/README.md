# The Constitution Acts, 1867 to 1982

The Constitution Acts as consolidated by the Department of Justice Canada, "The Constitution Acts 1867 to 1982" on the Justice Laws Website: the text in force, with every amendment the consolidation shows. Each folder holds one Act, laid out like the Acts in this repository: `intro.md` for the title and preamble, one file per section (`s-091.md`, `s-090Q.1.md`) with the headings that begin it and its marginal notes, `schedule-<n>.md` for each schedule, and `endnotes.md` for the consolidation's endnotes the Act refers to (their numbers are printed in the text as on the page, e.g. "(45)").

| Folder | Act | Text | Sections |
| --- | --- | --- | ---: |
| [1867/](1867/) | Constitution Act, 1867 (30 & 31 Victoria, c. 3 (U.K.)) | English, the only official text | 155 |
| [canada-act-1982/](canada-act-1982/) | Canada Act 1982 (U.K.), 1982, c. 11 | English | 4 |
| [1982/](1982/) | Constitution Act, 1982, with the Canadian Charter of Rights and Freedoms (Part I) | English | 65 |
| [fr/canada-act-1982/](fr/canada-act-1982/) | Loi de 1982 sur le Canada (Schedule A, same authority: s. 3) | French | 4 |
| [fr/1982/](fr/1982/) | Loi constitutionnelle de 1982 (equally authoritative: s. 57) | French | 65 |

## Version

The consolidation page is dated 2026-11-26 ("Date modified"); retrieved 2026-12-09. The latest amendment it shows is section 90S.1 of the Constitution Act, 1867, added by The Saskatchewan First Act, S.S. 2023, c. 9 (endnote 114); the latest by Parliament is rule 2 of subsection 51(1), enacted by An Act to amend the Constitution Act, 1867 (electoral representation), S.C. 2022, c. 6, in force on royal assent on 23 June 2022 (endnote 27). Sections 90Q.1, 90Q.2, 90S.1 and 128Q.1 were added by Acts of Quebec and Saskatchewan that, in the endnotes' words, aim to amend the constitution of the province under section 45 of the Constitution Act, 1982 (endnotes 113 to 115); the consolidation prints them.

The commits are dated the day each Act came into force, at noon in Ottawa: the Constitution Act, 1867 on 1 July 1867 (committed as 1970-01-01, as dates before 1970 are clamped; the true day is in the `In-force:` trailer) and the Acts of 1982 on 17 April 1982 (section 15 of the Charter came into force on 17 April 1985: section 32(2)). Each commit holds the current consolidated text, not the text as first enacted.

## Not included

- The French version of the Constitution Act, 1867 that the Justice Laws Website publishes: it has no official status (no French version has been enacted; see section 55 of the Constitution Act, 1982).
- The other instruments in the Justice Laws "Constitutional Documents" set (<https://laws-lois.justice.gc.ca/eng/const-index.html>), among them the Acts listed in the Schedule to the Constitution Act, 1982.
- Earlier versions of the text.

## Source

Official text from the Department of Justice Canada, Justice Laws Website:

- <https://laws-lois.justice.gc.ca/eng/Const/FullText.html>, sha256 `e667b7e5ad4a86385bc5523a26bf43d6b725fb63e4ae2a8dda89d44d8f29713b`
- <https://laws-lois.justice.gc.ca/fra/Const/TexteComplet.html>, sha256 `b5b0385061717fa04b616bfd52995d9f6aa69565e3d6b53044d66cc76f275e04`

To rebuild these files and their commits: `python tools/constitution/append.py --help`.
