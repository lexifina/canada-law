"""Correction pass: reads every version main holds of every law again, with the reader as it is now, and appends a
labelled correction commit for each version whose text the reader now makes differently.

    python -X utf8 tools/correct.py --xml <clone of justicecanada/laws-lois-xml> --upto <XML commit> --repo <clone of
                                    lexifina/canada-law> [--laws SOR-2014-60 C.R.C.,_c._945] [--jobs 8] [--dry-run]

For each law (P-8.6 and A-1, read from the Justice Laws Website's point-in-time pages by build.py, are left out):

- The versions main holds are the In-force days of its commits that name a consolidation (`Consolidated:`). Each is read
  back from main as tools/on_date.py reads it.
- Each is made again from the XML repository read up to the newest consolidation main names for the law (the transform
  from --upto): with xmlsource.versions, or, for a law main holds as one file (`text.md`), from that day's
  consolidation with lawtext.whole_text. A law held as one file of one line (the "whole visible text as one line" of
  REPRODUCE.md, decision 13) is read into sections if read_version splits it in document order and the sections have the
  same words in the same order as the whole text (check_repo.official_words); otherwise it is one file in the line
  format.
- From the first version that differs, every later version is appended, oldest first, as one correction commit holding
  that version's whole act (`Kind: correction`, `Corrects: <law> <from>..<to>`, `Supersedes:` the commit main reads for
  that day, `Reason`, `Act-path`, `Files`, `Consolidated`), the last one with an open range: the text in force now,
  corrected, at the tip. Author: the author of the commit it supersedes, at noon in Ottawa on the In-force day;
  committer: Lexifina, at the published head's committer time plus one second per commit. Laws in folder order.
- A law read into sections gets its README.md (the list of its files) in one documentation commit after them.

The same main and the same XML give the same commits with the same hashes.
"""
from __future__ import annotations

import argparse
import datetime as dt
import collections
import io
import json
import multiprocessing as mp
import re
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lawtext as B  # noqa: E402
import xmlsource as S  # noqa: E402
import check_repo as K  # noqa: E402

FROM_PAGES = {'P-8.6', 'A-1'}
GITHUB_BLOB = re.compile(r'laws-lois-xml/blob/([0-9a-f]{40})/(eng/(?:acts|regulations)/.+\.xml)$')


def git(repo, *args, input=None) -> bytes:
    out = subprocess.run(['git', *args], cwd=repo, capture_output=True, input=input)
    if out.returncode:
        raise SystemExit(f'git {" ".join(args)} failed: {out.stderr.decode(errors="replace")}')
    return out.stdout


def law_dir(ident: str) -> str:
    return f'acts/{ident}' if re.fullmatch(r'[A-Z]-[0-9.]+', ident) else f'regulations/{ident}'


def inventory(repo) -> dict:
    """{law: [(sha, in-force, [consolidated urls], (author name, email)), ...]}, newest first (git log order)."""
    out = git(repo, 'log', '--format=%x01%H%x02%an%x02%ae%x02%(trailers:key=In-force,valueonly,separator=)%x02'
              '%(trailers:key=Consolidated,valueonly,separator=%x03)', '--name-only', 'main').decode('utf-8')
    inv = collections.defaultdict(list)
    for block in out.split('\x01')[1:]:
        head, _, names = block.partition('\n')
        sha, an, ae, day, cons = head.split('\x02')
        laws = set()
        for p in names.split('\n'):
            parts = p.strip().split('/')
            if len(parts) > 2 and parts[0] in ('acts', 'regulations'):
                laws.add(parts[1])
            elif len(parts) == 2 and parts[0] not in ('tools', 'data', 'vulnerabilities', 'visualisations',
                                                      'constitution', 'docs'):
                laws.add(parts[0])
        for law in laws:
            inv[law].append((sha, day.strip(), [c for c in cons.split('\x03') if c.strip()], (an, ae)))
    return inv


def commit_on(rows, day):
    """The commit tools/on_date.py reads on a day: the first in git log order whose In-force day is not after it."""
    return next((r for r in rows if r[1] and r[1] <= day), None)


def one_line(files: dict) -> bool:
    return set(files) == {'text.md'} and files['text.md'].count('\n') <= 1


def as_sections(html: bytes) -> dict | None:
    """The files of one consolidation by section, if read_version reads it in document order without losing a word."""
    try:
        v = B.read_version(html)
    except SystemExit:
        return None
    if sorted(v['order'], key=B.unit_order) != v['order']:
        return None
    text = '\n'.join(v['units'][k]['text'] for k in v['order'])
    if K.repo_words(text) != K.official_words(html):
        return None
    return {'files': {B.file_name(k): v['units'][k]['text'] for k in v['order']},
            'labels': {B.file_name(k): v['units'][k]['label'] for k in v['order']}}


def made_again(args, law, rows) -> dict:
    """{day: {'files', 'url', 'labels'?}} for every held day, and how the law is laid out."""
    rel = None
    newest = None
    for r in rows:
        for c in r[2]:
            m = GITHUB_BLOB.search(c.strip())
            if m:
                rel = m.group(2)
                newest = newest or m.group(1)
    src = S.Source(Path(args.xml), args.upto)
    states = src.states(rel)
    cut = next((i for i, st in enumerate(states) if st['commit'] == newest), None)
    if cut is None:
        raise SystemExit(f'{law}: {newest[:12]} is not a state of {rel} up to {args.upto}')
    states = states[:cut + 1]
    days = sorted({r[1] for r in rows if r[1] and r[2]})
    held = {d: K.files_at(args.repo, commit_on(rows, d)[0], law) for d in days}
    out = {}
    if all(set(f) == {'text.md'} for f in held.values()):
        last = {}
        for st in states:
            a = S.root_attrs(st['raw'])
            last[a.get('lims:lastAmendedDate') or a.get('lims:pit-date')] = st
        for d in days:
            st = last[d]
            html = src.html(st['raw'], 'x')
            sec = as_sections(html) if one_line(held[d]) else None
            if sec:
                out[d] = {'files': sec['files'], 'labels': sec['labels'], 'url': st['url'], 'layout': 'sections'}
            else:
                out[d] = {'files': {'text.md': B.whole_text(html)}, 'url': st['url'], 'layout': 'text'}
    else:
        try:
            vs = S.versions(src, rel, [], states=states)
        except SystemExit:
            # a state main does not hold (held back: the reader cannot parse it): read the held days' own
            # consolidations only
            last = {}
            for st in states:
                a = S.root_attrs(st['raw'])
                last[a.get('lims:lastAmendedDate') or a.get('lims:pit-date')] = st
            vs = [{'from': d, 'units': src.parsed(last[d]['raw'])['units'], 'url': last[d]['url']} for d in days]
        by = {v['from']: v for v in vs}
        for d in days:
            v = by[d]
            out[d] = {'files': {B.file_name(k): u['text'] for k, u in v['units'].items()}, 'url': v['url'],
                      'layout': 'sections'}
    return {'days': days, 'held': held, 'made': out}


FIXES = {
    'image': 'the alternative text of each image written out as [Image: ...]',
    'note': 'the editorial note "[NOTE: ...; see ...]" that Justice Canada\'s transform splits on ";" read as one '
            'item again',
    'date': 'the days in the opening lines (registration, the order that made the regulation) padded as the site '
            'prints them',
    'other': 'headings, their historical notes and labels, and text outside elements read as the page prints them',
    'sections': 'the whole text, stored on one line, read into one file per section',
    'text': 'the whole text, stored on one line, written in the line format (headings, lists and notes on lines of '
            'their own)',
}


def kinds(old: str | None, new: str | None) -> set[str]:
    o, n = old or '', new or ''
    out = set()
    if n.count('[Image:') > o.count('[Image:'):
        out.add('image')
    if re.search(r'\[NOTE: Application provisions are not included in the consolidated text\n', o):
        out.add('note')
    pad = re.compile(r'(?<![0-9])([0-9]{4})\s*-\s*([0-9]{1,2})\s*-\s*([0-9]{1,2})(?![0-9])')
    if pad.search(o) and pad.sub(lambda m: f'{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}', o) != o:
        out.add('date')
    return out or {'other'}


def work(task):
    args, law, rows, tmp = task
    B.TOLERANT = True     # in each worker process too
    try:
        r = made_again(args, law, rows)
    except SystemExit as exc:
        return law, {'error': str(exc)}
    diff = [d for d in r['days'] if r['held'][d] != r['made'][d]['files']]
    if not diff:
        return law, {}
    todo = r['days'][r['days'].index(diff[0]):]
    path = Path(tmp) / f'{law}.json'
    path.write_text(json.dumps({d: {'held': r['held'][d], **r['made'][d]} for d in todo}, ensure_ascii=False),
                    encoding='utf-8')
    return law, {'path': str(path), 'days': todo}


def title_of(files: dict) -> str:
    first = files.get('intro.md') or files.get('text.md') or ''
    return first.split('\n')[0].strip()


def wrap(text: str) -> list[str]:
    return textwrap.wrap(text, 118, break_long_words=False, break_on_hyphens=False)


def message(law, d, nxt, last, v, sup, n_changed, fixes, files):
    title = title_of(v['files'])
    span = f'in force from {d}' + (f' to {nxt}' if nxt else '')
    lines = [f'{law}: the text in force now, corrected (in force from {d})' if last else
             f'{law}: version in force from {d}, corrected', '']
    lines += wrap(f'The text of {title} {span}, read again from the same consolidation in Justice Canada\'s XML '
                  f'repository of the consolidated Acts and regulations with the reader as corrected on 2026-12-17 '
                  f'(tools/lawtext.py, tools/xmlsource.py): {"; ".join(FIXES[f] for f in fixes)}. '
                  f'{n_changed} file{"s" if n_changed != 1 else ""} differ{"s" if n_changed == 1 else ""} from the '
                  f'text published for this version ({sup[:12]}); no word of the law is changed.')
    lines += ['']
    lines += wrap('Appended as a labelled correction commit: the history is not re-sorted, and readers apply it to '
                  'the days in its Corrects range. Its tree holds this version\'s whole act, so tools/on_date.py '
                  'reads it by its In-force day.' + (' It is the last of the corrections to this law: the text in '
                                                     'force now, at the tip.' if last else ''))
    lines += ['']
    trailers = ['Kind: correction', f'In-force: {d}', f'Corrects: {law} {d}..{nxt or ""}', f'Supersedes: {sup}',
                'Reason: conversion faults corrected: ' + '; '.join(FIXES[f] for f in fixes),
                f'Act-path: {law_dir(law)}']
    trailers += [f'Files: {law_dir(law)}/{f}' for f in files]
    trailers += [f'Consolidated: {v["url"]}']
    return '\n'.join(lines + trailers) + '\n'


def readme(law, d, v) -> str:
    title = title_of(v['files'])
    kind = 'acts' if law_dir(law).startswith('acts') else 'regulations'
    out = [f'# {title} ({law})', '', f'<https://laws-lois.justice.gc.ca/eng/{kind}/{law}/>', '',
           f'The current consolidation in Justice Canada\'s XML repository, in force from {d}: the oldest version '
           'available in this record for now.', '', '| Provision | File | Changes | Last changed |',
           '| --- | --- | ---: | --- |']
    for f, label in v['labels'].items():
        out.append(f'| {label} | [{f}]({f}) | 0 |  |')
    return '\n'.join(out) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xml', required=True)
    ap.add_argument('--upto', required=True, help='the XML commit whose transform is used (laws-lois-xml)')
    ap.add_argument('--repo', required=True)
    ap.add_argument('--laws', nargs='*', default=[], help='law folders (default: every law)')
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--docs-date', default='2026-12-17')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    B.TOLERANT = True
    repo = Path(args.repo)
    head = git(repo, 'rev-parse', 'main').decode().strip()
    if git(repo, 'status', '--porcelain', '--untracked-files=no').strip():
        raise SystemExit(f'{repo} has uncommitted changes')
    ct, tz = git(repo, 'log', '-1', '--format=%ct %ci', 'main').decode().split()[0::3]
    ct = int(ct)
    inv = inventory(repo)
    laws = [l for l in (args.laws or sorted(inv, key=law_dir)) if l not in FROM_PAGES]
    tmp = tempfile.mkdtemp(prefix='correct-')
    with mp.Pool(args.jobs) as pool:
        res = dict(pool.imap_unordered(work, [(args, l, inv[l], tmp) for l in laws], chunksize=1))
    errors = {l: r['error'] for l, r in res.items() if 'error' in r}
    todo = [l for l in sorted(res, key=law_dir) if res[l].get('path')]
    summary = {'head': head, 'laws_read': len(laws), 'errors': errors, 'laws': len(todo),
               'commits': sum(len(res[l]['days']) for l in todo), 'per_law': {l: res[l]['days'] for l in todo}}
    if args.dry_run or not todo or errors:
        print(json.dumps(summary, indent=1))
        if errors:
            raise SystemExit('stopped: errors')
        return
    stream = io.BytesIO()
    mark = 0
    seq = [0]
    readmes = {}
    for law in todo:
        vs = json.loads(Path(res[law]['path']).read_text(encoding='utf-8'))
        days = list(vs)
        rows = inv[law]
        prev_files = None
        for i, d in enumerate(days):
            v = vs[d]
            last = i == len(days) - 1
            nxt = None if last else (dt.date.fromisoformat(days[i + 1]) - dt.timedelta(days=1)).isoformat()
            sup_row = commit_on(rows, d)
            sup, author = sup_row[0], sup_row[3]
            held, files = v['held'], v['files']
            changed = sorted(f for f in set(held) | set(files) if held.get(f) != files.get(f))
            fixes = set()
            for f in changed:
                fixes |= kinds(held.get(f), files.get(f))
            if one_line(held):
                fixes = {v['layout']} | (fixes & {'image', 'note', 'date'})
            fixes = [f for f in FIXES if f in fixes]
            msg = message(law, d, nxt, last, v, sup, len(changed), fixes, changed).encode('utf-8')
            mark += 1
            ct += 1
            stream.write(f'commit refs/heads/main\nmark :{mark}\n'
                         f'author {author[0]} <{author[1]}> {B.commit_date(d, seq)[1:]}\n'
                         f'committer {B.COMMITTER[0]} <{B.COMMITTER[1]}> {ct} {tz}\n'.encode('utf-8'))
            stream.write(b'data %d\n' % len(msg) + msg + b'\n')
            stream.write((f'from {head}\n' if mark == 1 else f'from :{mark - 1}\n').encode())
            # the whole act of this version: its files, and none of the others the folder held
            before = prev_files if prev_files is not None else K.files_at(str(repo), head, law)
            for f in sorted(set(before) - set(files)):
                stream.write(f'D {law_dir(law)}/{f}\n'.encode('utf-8'))
            for f in sorted(files, key=lambda f: B.unit_order(f[:-3])):
                data = files[f].encode('utf-8')
                stream.write(f'M 100644 inline {law_dir(law)}/{f}\n'.encode('utf-8') + b'data %d\n' % len(data) +
                             data + b'\n')
            stream.write(b'\n')
            prev_files = files
            if last and v['layout'] == 'sections' and one_line(held):
                readmes[law] = readme(law, d, v)
    if readmes:
        mark += 1
        ct += 1
        msg = '\n'.join([f'README of {len(readmes)} laws read into sections', ''] + wrap(
            f'{len(readmes)} laws held as one file of one line are now one file per section (the corrections before '
            'this commit); each law\'s README.md lists its files. No law text changes in this commit.') +
            ['', f'In-force: {args.docs_date}', 'Kind: documentation']) + '\n'
        when = B.commit_date(args.docs_date, seq)[1:]
        stream.write(f'commit refs/heads/main\nmark :{mark}\nauthor {B.COMMITTER[0]} <{B.COMMITTER[1]}> {when}\n'
                     f'committer {B.COMMITTER[0]} <{B.COMMITTER[1]}> {ct} {tz}\n'.encode('utf-8'))
        stream.write(b'data %d\n' % len(msg.encode()) + msg.encode() + b'\n')
        stream.write(f'from :{mark - 1}\n'.encode())
        for law in sorted(readmes, key=law_dir):
            data = readmes[law].encode('utf-8')
            stream.write(f'M 100644 inline {law_dir(law)}/README.md\n'.encode('utf-8') + b'data %d\n' % len(data) +
                         data + b'\n')
        stream.write(b'\n')
    git(repo, 'fast-import', '--quiet', input=stream.getvalue())
    summary['new_head'] = git(repo, 'rev-parse', 'main').decode().strip()
    summary['readmes'] = sorted(readmes)
    print(json.dumps({k: v for k, v in summary.items() if k != 'per_law'}, indent=1))


if __name__ == '__main__':
    main()
