"""Prints an act, or one provision of it, as it stood on a given day, from this repository's history.

    python tools/on_date.py 2019-01-01 P-8.6 7            # section 7 of PIPEDA on 1 January 2019
    python tools/on_date.py 2019-01-01 P-8.6 4.01         # section 4.01
    python tools/on_date.py 2020-01-01 A-1                # the whole Access to Information Act on 1 January 2020
    python tools/on_date.py 2010-01-01 A-1 schedule-i     # Schedule I

Each commit carries the day its change took effect in an `In-force:` trailer, which is the source of truth (not the
commit date, which is noon in Ottawa on that day). The text in force on a day is the last commit on or before it.
Changes published but not yet in force would be on the branch "future"; a date after today reads from there.
Standard library only.
"""
import datetime as dt
import re
import subprocess
import sys


def git(*args: str) -> str:
    return subprocess.run(['git', *args], capture_output=True, text=True, encoding='utf-8', check=True).stdout


ACT_ID = re.compile(r'[A-Z]-[0-9.]+')


def folder(act: str) -> str:
    """An act's folder: acts/<consolidated number> for an Act, regulations/<identifier> for a regulation. Until
    2026-12-17 every law folder was at the top of the repository, so commits before then hold it there."""
    return f'acts/{act}' if ACT_ID.fullmatch(act) else f'regulations/{act}'


def folder_at(commit: str, act: str) -> str:
    """The act's folder in a given commit: its folder now, or the top-level one before the move."""
    return folder(act) if git('ls-tree', '--name-only', commit, folder(act)).strip() else act


def order(path: str) -> tuple:
    """The order of the act's files: the title, the sections by number, the schedules."""
    name = path.rsplit('/', 1)[1][:-3]
    if name == 'intro':
        return (0, 0, ())
    m = re.fullmatch(r's-(\d+)((?:\.\d+)*)(?:-(?:to|and)-.*)?', name)
    if m:
        return (1, int(m.group(1)), tuple(m.group(2).split('.')[1:]))
    if name.startswith('schedule'):
        rest = name[len('schedule'):].lstrip('-')
        roman = {'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8, 'ix': 9, 'x': 10}
        if rest.isdigit() or rest in roman or not rest or re.fullmatch(r'[0-9a-z.]+', rest):
            return (2, int(rest) if rest.isdigit() else roman.get(rest, 0), (rest,))
        # Other labels ('schedule-to-part-xx.1', 'schedule-form-5.0031'): those to a Part, then the rest, then forms;
        # numbers by value (decimal parts as written), Roman numerals by value.
        rank = 0 if rest.startswith('to-part') else 2 if rest.startswith('form') else 1
        return (2, 1000 + rank, natural(rest))
    return (3, 0, (name,))


ROMAN = re.compile(r'(?=[ivxlcdm])m*(c[md]|d?c{0,3})(x[cl]|l?x{0,3})(i[xv]|v?i{0,3})')


def natural(rest: str) -> tuple:
    vals = {'i': 1, 'v': 5, 'x': 10, 'l': 50, 'c': 100, 'd': 500, 'm': 1000}
    out = []
    for t in re.findall(r'[0-9]+(?:\.[0-9]+)*|[a-z]+', rest):
        if t[0].isdigit():
            whole, _, frac = t.partition('.')
            out.append((0, int(whole), frac))
        elif ROMAN.fullmatch(t):
            n = 0
            for a, b in zip(t, t[1:] + ' '):
                n += -vals[a] if b != ' ' and vals[b] > vals[a] else vals[a]
            out.append((0, n, ''))
        else:
            out.append((1, 0, t))
    return tuple(out)


def file_for(key: str) -> str:
    """'7' -> s-007.md, '4.01' -> s-004.01.md; anything else is a file name ('schedule-i', 'intro')."""
    m = re.fullmatch(r'(\d+)((?:\.\d+)*)', key)
    if m:
        return f's-{int(m.group(1)):03d}{m.group(2)}.md'
    return key if key.endswith('.md') else f'{key}.md'


SPAN = re.compile(r'(?:(.*\S)\s+)?(\d{4}-\d{2}-\d{2})\.\.(\d{4}-\d{2}-\d{2})')


def closed_corrections(branch: str, names: list[str]) -> list[tuple[str, str, str, list[str]]]:
    """(commit, from, to, Files) of the correction commits touching the act whose Corrects line closes its range
    (<act> <from>..<to>), oldest first. Such a commit is no version of its own: its files are laid over the version in
    force on the days of its range only (files_on), as tools/on.py and global-law's tools/law.py read it."""
    out = git('log', '--no-merges', '--grep=^Kind: *correction', '--format=%H%x1f%(trailers:key=Corrects,valueonly,'
              'separator=%x1e)%x1f%(trailers:key=Files,valueonly,separator=%x1e)%x1d', branch, '--', *names)
    found = []
    for rec in out.split('\x1d'):
        h, cor, named = (rec.strip('\n').split('\x1f') + ['', ''])[:3]
        for line in cor.split('\x1e'):
            m = SPAN.fullmatch(line.strip())
            if h and m:
                found.append((h, m.group(2), m.group(3), [p.strip() for p in named.split('\x1e') if p.strip()]))
    return found[::-1]


def files_on(day: str, where: str, commit: str | None, names: list[str], fixes: list) -> dict[str, str]:
    """{path: blob id} of the act's files (under `where`, its folder in `commit`) on the day: the commit's, then each
    closed-range correction holding the day, oldest first: the files it names (Files:, else the files it changes),
    under whichever name the act had in that correction, or absent where its tree lacks them."""
    def ls(c: str, *paths: str) -> dict[str, str]:
        out = {}
        for entry in git('-c', 'core.quotePath=false', 'ls-tree', '-r', c, '--', *paths).splitlines():
            meta, _, p = entry.partition('\t')
            out[p] = meta.split()[2]
        return out

    def here(p: str) -> str | None:
        for n in names:
            if p == n or p.startswith(n + '/'):
                return where + p[len(n):]
        return None
    files = ls(commit, f'{where}/') if commit else {}
    for h, a, b, named in fixes:
        if not a <= day <= b:
            continue
        if not named:
            named = git('-c', 'core.quotePath=false', 'diff-tree', '-r', '--no-renames', '--no-commit-id',
                        '--name-only', f'{h}^', h, '--', *names).split('\n')
        named = [p for p in named if p and here(p)]
        have = ls(h, *named) if named else {}
        for p in named:
            if p in have:
                files[here(p)] = have[p]
            else:
                files.pop(here(p), None)
    return files


_FIXES: list = []


def commit_on(day: str, act: str) -> str:
    branch = 'future' if day > dt.date.today().isoformat() and git('branch', '--list', 'future').strip() else 'main'
    out = git('log', '--format=%H%x09%(trailers:key=In-force,valueonly,separator=)', branch, '--', folder(act), act)
    _FIXES[:] = closed_corrections(branch, [folder(act), act])
    # documentation commits (the layout move of 2026-12-17 and its map carry an In-force line) are no versions
    docs = set(git('log', '--format=%H', '--grep=^Kind: *documentation', branch, '--', folder(act), act).split())
    skip = {f[0] for f in _FIXES}
    for line in out.splitlines():
        h, _, d = line.partition('\t')
        if h not in skip and h not in docs and d.strip() and d.strip() <= day:
            return h
    return ''


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    day, act = sys.argv[1], sys.argv[2].strip('/')
    act = act.split('/', 1)[1] if act.startswith(('acts/', 'regulations/')) else act  # its folder now names it too
    dt.date.fromisoformat(day)
    commit = commit_on(day, act)
    if not commit and not any(a <= day <= b for _, a, b, _ in _FIXES):
        sys.exit(f'{act} is not in the record on {day} (the record starts with its first point-in-time version).')
    where = folder_at(commit, act) if commit else folder(act)
    blobs = files_on(day, where, commit, [folder(act), act], _FIXES)
    if len(sys.argv) > 3:
        name = file_for(sys.argv[3])
        if f'{where}/{name}' not in blobs:
            sys.exit(f'{where}/{name} was not in the text on {day}.')
        sys.stdout.write(git('cat-file', 'blob', blobs[f'{where}/{name}']))
        return
    files = [f for f in blobs if f.endswith('.md') and not f.endswith('/README.md')]
    files = sorted(files, key=order)
    # One `git cat-file --batch` for all the files, not one `git show` per file.
    data = subprocess.run(['git', 'cat-file', '--batch'], input=''.join(f'{blobs[f]}\n' for f in files).encode('utf-8'),
                          capture_output=True, check=True).stdout
    pos = 0
    for _ in files:
        nl = data.index(b'\n', pos)
        size = int(data[pos:nl].split()[2])
        sys.stdout.write(data[nl + 1:nl + 1 + size].decode('utf-8') + '\n')
        pos = nl + 1 + size + 1


if __name__ == '__main__':
    main()
