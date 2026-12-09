"""The Constitution Acts, 1867 to 1982, as consolidated by the Department of Justice Canada, appended to this repository
under constitution/.

    python tools/constitution/append.py --src DIR [--parent REV] [--retrieved YYYY-MM-DD] [--check]

What it does:
1. Reads the consolidation's full-text pages from DIR, downloading them first if they are missing:
   https://laws-lois.justice.gc.ca/eng/Const/FullText.html (English) and
   https://laws-lois.justice.gc.ca/fra/Const/TexteComplet.html (French).
2. Splits each page into its Acts (Constitution Act, 1867; Canada Act 1982; Constitution Act, 1982) and each Act into
   files laid out like the other Acts here (see README.md, "Files"): intro.md (title and preamble), s-NNN.md (one per
   section, with the headings that begin it and its marginal notes), schedule-N.md, plus endnotes.md (the
   consolidation's endnotes that the Act refers to) and a README.md listing the files. The English text of all three
   Acts is kept, and the French text of the two Acts of 1982, which is equally authoritative (Canada Act 1982, s. 3;
   Constitution Act, 1982, s. 57). The French version of the 1867 Act on the same site has no official status and is
   left out.
3. Checks the files against the pages independently of the conversion (tags stripped from the raw HTML, white space
   ignored): the sections, schedules and preamble of each Act in order must give back the page's text of that Act
   exactly, and each endnote the page's note. Stops if anything differs.
4. Writes three commits on top of REV (default HEAD) with git plumbing, without touching the work tree or the index,
   and prints the last one: the 1867 Act (dated 1970-01-01, as dates before 1970 are clamped, its true day 1867-07-01 in
   the In-force trailer), the 1982 Acts (1982-04-17), then constitution/README.md and this file. Each is dated noon in
   Ottawa (America/Toronto). Move the branch yourself, e.g. `git update-ref refs/heads/main <sha>`.
   With --check it stops after step 3.

Standard library only. The commits are the same for the same pages, --parent and --retrieved (default: today).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import html.parser
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

SOURCES = {
    'en': 'https://laws-lois.justice.gc.ca/eng/Const/FullText.html',
    'fr': 'https://laws-lois.justice.gc.ca/fra/Const/TexteComplet.html',
}
FILES = {'en': 'FullText_en.html', 'fr': 'FullText_fr.html'}
ACTS = ['1867', 'canada-act-1982', '1982']          # in page order
TITLES = {
    ('en', '1867'): 'CONSTITUTION ACT, 1867',
    ('en', 'canada-act-1982'): 'CANADA ACT 1982',
    ('en', '1982'): 'CONSTITUTION ACT, 1982',
    ('fr', '1867'): 'LOI CONSTITUTIONNELLE DE 1867',
    ('fr', 'canada-act-1982'): 'LOI DE 1982 SUR LE CANADA',
    ('fr', '1982'): 'LOI CONSTITUTIONNELLE DE 1982',
}
KEEP = [('en', '1867'), ('en', 'canada-act-1982'), ('en', '1982'), ('fr', 'canada-act-1982'), ('fr', '1982')]
COMMITTER = ('Lexifina', 'canada-law@lexifina.com')

# ---------------------------------------------------------------- a small DOM

VOID = {'br', 'img', 'hr', 'meta', 'link', 'input', 'wbr', 'col', 'area', 'base', 'source'}


class Node:
    def __init__(self, tag: str, attrs):
        self.tag = tag
        self.attrs = dict(attrs)
        self.kids: list = []

    def cls(self) -> list[str]:
        return (self.attrs.get('class') or '').split()

    def elements(self) -> list['Node']:
        return [k for k in self.kids if isinstance(k, Node)]


class Builder(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node('#root', [])
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        n = Node(tag, attrs)
        self.stack[-1].kids.append(n)
        if tag not in VOID:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].kids.append(Node(tag, attrs))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].kids.append(data)


def parse(text: str) -> Node:
    b = Builder()
    b.feed(text)
    b.close()
    return b.root


def find(n, pred):
    if not isinstance(n, Node):
        return None
    if pred(n):
        return n
    for k in n.kids:
        r = find(k, pred)
        if r is not None:
            return r
    return None


def find_all(n, pred, out=None):
    out = [] if out is None else out
    if isinstance(n, Node):
        if pred(n):
            out.append(n)
        for k in n.kids:
            find_all(k, pred, out)
    return out


# ---------------------------------------------------------------- text, as the repository's tools/lawtext.py lays it out

BLOCKS = {'p', 'li', 'ul', 'ol', 'dl', 'dt', 'dd', 'div', 'figure', 'figcaption', 'table', 'header', 'hgroup',
          'section', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'thead', 'tbody', 'tr', 'td', 'th', 'blockquote', 'footer',
          'aside'}
HEADING_LEVEL = {'h2': 2, 'h3': 3, 'h4': 4, 'h5': 5, 'h6': 6}


def clean(s: str) -> str:
    return re.sub(r'\s+', ' ', s.replace('­', '')).strip()


def hidden(x) -> bool:
    return isinstance(x, Node) and ('wb-invisible' in x.cls() or x.tag in ('script', 'style'))


def keep(x) -> str:
    """An element's text as the page shows it, unnormalised; screen-reader text (wb-invisible) left out."""
    if isinstance(x, str):
        return x
    if hidden(x):
        return ''
    return ''.join(keep(k) for k in x.kids)


def inline_text(e) -> str:
    """All the text of an element, block boundaries as spaces."""
    parts = []

    def walk(x):
        if isinstance(x, str):
            parts.append(x)
            return
        if hidden(x):
            return
        if x.tag == 'br' or x.tag in BLOCKS:
            parts.append(' ')
        for k in x.kids:
            walk(k)
        if x.tag in BLOCKS:
            parts.append(' ')
    for k in e.kids:
        walk(k)
    return clean(''.join(parts))


def table_lines(t: Node, depth: int) -> list[tuple[int, str]]:
    """A table as one line per row, the cells separated by ' | ' (empty cells dropped)."""
    out = []
    for tr in find_all(t, lambda n: n.tag == 'tr'):
        cells = [inline_text(td) for td in tr.elements() if td.tag in ('td', 'th')]
        row = ' | '.join(c for c in cells if c)
        if row:
            out.append((depth, row))
    return out


def flow(e: Node, depth: int) -> list[tuple[int, str]]:
    """A block as (depth, text) lines: list items one level deeper, each paragraph one line, a marginal note its own
    line 'Marginal note: ...', a table one line per row."""
    out: list[tuple[int, str]] = []
    buf: list[str] = []

    def flush(d):
        t = clean(''.join(buf))
        buf.clear()
        if t:
            out.append((d, t))

    def walk(x, d):
        if isinstance(x, str):
            buf.append(x)
            return
        if hidden(x):
            return
        cls = x.cls()
        if x.tag == 'dt':
            return
        if x.tag == 'table':
            flush(d)
            out.extend(table_lines(x, d))
            return
        if x.tag == 'p' and 'MarginalNote' in cls:
            flush(d)
            out.append((d, f'Marginal note: {clean(keep(x))}'))
            return
        if x.tag in ('ul', 'ol', 'dl'):
            flush(d)
            for c in x.elements():
                walk(c, d + 1)
            return
        if x.tag == 'div' and any(k.startswith('listItemBlock') for k in cls):
            # a list item printed as a label block and a text block: one line, '1. Ontario;'
            flush(d)
            label = ''
            for c in x.elements():
                if 'listItemLabel' in c.cls():
                    label = clean(keep(c))
                    continue
                start = len(out)
                walk(c, d)
                flush(d)
                if label and len(out) > start:
                    out[start] = (out[start][0], f'{label} {out[start][1]}')
                elif label:
                    out.append((d, label))
                label = ''
            if label:
                out.append((d, label))
            return
        if x.tag in BLOCKS:
            flush(d)
            for c in x.kids:
                if isinstance(c, Node) and (c.tag in BLOCKS or c.tag == 'br'):
                    flush(d)
                    if c.tag != 'br':
                        walk(c, d)
                else:
                    buf.append(keep(c))
            flush(d)
            return
        buf.append(keep(x))

    walk(e, depth)
    flush(depth)
    return out


def heading_text(h: Node) -> str:
    """A heading's parts (its label and its title) joined by a space."""
    parts = []
    for c in h.kids:
        if isinstance(c, str):
            parts.append(c)
        elif not hidden(c):
            parts.append(keep(c))
    return clean(' '.join(p for p in parts if p.strip()))


def render(lines: list[tuple[int, str]]) -> str:
    out = []
    for d, t in lines:
        if d < 0:
            out.append('#' * (-d) + ' ' + t)
        elif d == 0:
            out.append(t)
        else:
            out.append('  ' * (d - 1) + '- ' + t)
    return '\n\n'.join(out) + '\n'


def section_key(num: str) -> str:
    """'4' -> 's-004', '16.1' -> 's-016.1', '90Q.1' -> 's-090Q.1': the whole part padded to three digits."""
    m = re.fullmatch(r'(\d+)([A-Z]?(?:\.\d+)*)', num)
    if not m:
        raise SystemExit(f'unexpected section number {num!r}')
    return f's-{int(m.group(1)):03d}{m.group(2)}'


ORDINALS = {'FIRST': 1, 'SECOND': 2, 'THIRD': 3, 'FOURTH': 4, 'FIFTH': 5, 'SIXTH': 6,
            'PREMIÈRE': 1, 'DEUXIÈME': 2, 'TROISIÈME': 3, 'QUATRIÈME': 4, 'CINQUIÈME': 5, 'SIXIÈME': 6}


def schedule_key(label: str) -> tuple[str, str]:
    m = re.match(r'THE (\w+) SCHEDULE|(\w+) ANNEXE', label)
    if m:
        n = ORDINALS[m.group(1) or m.group(2)]
        return f'schedule-{n}', (f'Schedule {n}' if m.group(1) else f'Annexe {n}')
    return 'schedule', ('Schedule' if label.startswith('Schedule') else 'Annexe')


# ---------------------------------------------------------------- the page as Acts

def note_refs(n) -> list[int]:
    return [int(m.group(1)) for a in find_all(n, lambda x: x.tag == 'a')
            for m in [re.fullmatch(r'(?:endNotes\.html)?#endf?(\d+)', a.attrs.get('href') or '')] if m]


def read_page(raw: str, lang: str) -> dict:
    doc = parse(raw)
    top = find(doc, lambda n: n.tag == 'div' and 'wb-txthl' in n.cls())
    secs = top.elements()
    if len(secs) != 3 or 'intro' not in secs[0].cls():
        raise SystemExit('page layout changed: expected the title, the body and the endnotes')
    acts: dict[str, dict] = {}
    act = None
    pending: list[tuple[int, str]] = []
    cur = None

    def new_act(key: str, title_node: Node):
        nonlocal act, cur
        if pending:
            raise SystemExit('headings with no section after them')
        act = {'key': key, 'units': {}, 'order': [], 'refs': set()}
        acts[key] = act
        cur = None
        u = unit('intro', 'Title and preamble' if lang == 'en' else 'Titre et préambule')
        u['lines'].extend(flow(title_node, 0))
        act['refs'].update(note_refs(title_node))

    def unit(key: str, label: str) -> dict:
        if key in act['units']:
            raise SystemExit(f'duplicate unit {key} in {act["key"]}')
        u = {'key': key, 'label': label, 'lines': []}
        act['units'][key] = u
        act['order'].append(key)
        return u

    new_act(ACTS[0], secs[0])
    for c in secs[1].elements():
        cls = c.cls()
        if c.tag == 'h2' and not cls:
            new_act(ACTS[len(acts)], c)
            continue
        act['refs'].update(note_refs(c))
        if c.tag == 'section' and 'order' in cls:
            act['units']['intro']['lines'].extend(pending + flow(c, 0))
            pending.clear()
            continue
        if c.tag in HEADING_LEVEL:
            pending.append((-HEADING_LEVEL[c.tag], heading_text(c)))
            continue
        if c.tag == 'p' and 'MarginalNote' in cls:
            pending.append((0, f'Marginal note: {clean(keep(c))}'))
            continue
        if 'Section' in cls:
            ids = [a.attrs['id'] for a in find_all(c, lambda x: x.tag == 'a' and 'sectionLabel' in x.cls())]
            if not ids or not ids[0].startswith('s-'):
                raise SystemExit(f'section without a label: {inline_text(c)[:80]}')
            num = ids[0][2:]
            if not num:                       # the Charter's preamble: it goes with the section after it
                pending.extend(flow(c, 0))
                continue
            cur = unit(section_key(num), f's. {num}' if lang == 'en' else f'art. {num}')
            cur['lines'] = pending[:] + flow(c, -1 if c.tag == 'ul' else 0)
            pending.clear()
            continue
        if c.tag == 'section':
            for s in c.elements():
                if 'Schedule' not in s.cls():
                    raise SystemExit(f'unexpected element in a schedule section: {s.tag} {s.cls()}')
                lab = find(s, lambda x: x.tag == 'h2')
                key, label = schedule_key(clean(keep(lab)))
                u = unit(key, label)
                u['lines'] = pending[:]
                pending.clear()
                for x in s.elements():
                    if x.tag == 'header':
                        for h in x.elements():
                            if h.tag in HEADING_LEVEL:
                                u['lines'].append((-HEADING_LEVEL[h.tag], heading_text(h)))
                    elif x.tag in HEADING_LEVEL:
                        u['lines'].append((-HEADING_LEVEL[x.tag], heading_text(x)))
                    else:
                        u['lines'].extend(flow(x, 0))
            cur = None
            continue
        if cur is None or pending:
            raise SystemExit(f'unexpected element outside a section: {c.tag} {cls}')
        cur['lines'].extend(flow(c, 0))          # words continuing the section before it
    if pending:
        raise SystemExit('headings with no section after them')
    if list(acts) != ACTS:
        raise SystemExit(f'page layout changed: Acts {list(acts)}')
    for key in ACTS:
        got = clean(re.sub(r'\(\d+\)$', '', render(acts[key]['units']['intro']['lines'][:1])))
        if got != TITLES[(lang, key)]:
            raise SystemExit(f'unexpected title {got!r} for {key}')
        for u in acts[key]['units'].values():
            u['text'] = render(u['lines'])

    notes: dict[int, str] = {}
    for tr in find_all(secs[2], lambda n: n.tag == 'tr'):
        tds = tr.elements()
        if len(tds) != 2:
            continue
        lab = find(tds[0], lambda n: re.fullmatch(r'endf?\d+', n.attrs.get('id') or ''))
        if lab is None:
            continue
        num = int(lab.attrs['id'].lstrip('endf'))
        lines = [(-2, f'({num})')]
        for x in tds[1].kids:
            lines.extend(flow(x, 0) if isinstance(x, Node) else ([(0, clean(x))] if x.strip() else []))
        notes[num] = render(lines)
    date = re.search(r'dateModified[^>]*>\s*﻿?(\d{4}-\d{2}-\d{2})', raw)
    return {'acts': acts, 'notes': notes, 'date': date.group(1) if date else None}


# ---------------------------------------------------------------- the check, independent of the conversion

def page_text(fragment: str) -> str:
    """Text of raw HTML: screen-reader spans and tags dropped, entities decoded, all white space removed."""
    s = re.sub(r'<span class="wb-invisible">[^<]*</span>', '', fragment)
    s = re.sub(r"<span class='wb-invisible'>[^<]*</span>", '', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = html.unescape(s).replace('­', '')
    return re.sub(r'\s+', '', s)


def file_text(md: str) -> str:
    out = []
    for line in md.split('\n'):
        line = re.sub(r'^#+ ', '', line)
        line = re.sub(r'^ *- ', '', line)
        line = re.sub(r'^Marginal note: ', '', line)
        out.append(line.replace(' | ', ''))
    return re.sub(r'\s+', '', ''.join(out))


def check(raw: str, page: dict, lang: str) -> list[str]:
    report = []
    main = raw[raw.index("<section class=\"intro\">"):]
    end = re.search(r'id="endf?1"', main).start()
    body, endnotes = main[:main.rindex('<section', 0, end)], main[main.rindex('<section', 0, end):]
    starts = [0] + [m.start() for m in re.finditer(r'<h2>', body)]
    if len(starts) != len(ACTS):
        raise SystemExit('check: Acts not found in the page')
    for i, key in enumerate(ACTS):
        span = body[starts[i]:starts[i + 1] if i + 1 < len(starts) else len(body)]
        src = page_text(span)
        if '|' in src:
            raise SystemExit('check: the page has a | of its own')
        act = page['acts'][key]
        pos, ok = 0, 0
        for k in act['order']:
            t = file_text(act['units'][k]['text'])
            if src.startswith(t, pos):
                ok += 1
                pos += len(t)
            else:
                raise SystemExit(f'check {lang} {key}: {k} differs from the page near {src[pos:pos + 80]!r}')
        if pos != len(src):
            raise SystemExit(f'check {lang} {key}: page text left over: {src[pos:pos + 80]!r}')
        labels = [x for x in re.findall(r'class="sectionLabel" id="s-([^"]*)"', span) if x]
        files = [k for k in act['order'] if k.startswith('s-')]
        if len(labels) != len(files):
            raise SystemExit(f'check {lang} {key}: {len(labels)} sections on the page, {len(files)} files')
        report.append(f'{lang} {key}: {ok}/{len(act["order"])} files match, {len(files)} sections')
    ids = [(int(m.group(1)), m.start()) for m in re.finditer(r'id="endf?(\d+)"', endnotes)]
    ok = 0
    for j, (num, at) in enumerate(ids):
        nxt = (endnotes.rindex('<p', 0, ids[j + 1][1]) if j + 1 < len(ids)
               else endnotes.index('</table>', endnotes.rindex('id="end')))
        start = endnotes.rindex('<p', 0, at)
        if page_text(endnotes[start:nxt]) == file_text(page['notes'][num]):
            ok += 1
        else:
            raise SystemExit(f'check {lang}: endnote {num} differs')
    report.append(f'{lang} endnotes: {ok}/{len(ids)} match')
    return report


# ---------------------------------------------------------------- the files

def notes_md(page: dict, refs: set[int], lang: str) -> str:
    head = '# Endnotes\n\n' if lang == 'en' else '# Notes\n\n'
    return head + '\n'.join(page['notes'][n] for n in sorted(refs))


DESCR = {
    ('en', '1867'): ('Constitution Act, 1867',
                     '30 & 31 Victoria, c. 3 (U.K.). The English text, the only official version.'),
    ('en', 'canada-act-1982'): ('Canada Act 1982', '1982, c. 11 (U.K.). The English text.'),
    ('en', '1982'): ('Constitution Act, 1982',
                     'Schedule B to the Canada Act 1982 (U.K.), 1982, c. 11. Part I is the Canadian Charter of Rights '
                     'and Freedoms. The English text; the French text, equally authoritative (s. 57), is in '
                     '[../fr/1982/](../fr/1982/).'),
    ('fr', 'canada-act-1982'): ('Loi de 1982 sur le Canada',
                                '1982, ch. 11 (R.-U.). La version française, à l’annexe A de la Loi, qui a force de '
                                'loi au Canada au même titre que la version anglaise correspondante (article 3).'),
    ('fr', '1982'): ('Loi constitutionnelle de 1982',
                     'Annexe B de la Loi de 1982 sur le Canada (R.-U.), 1982, ch. 11. La partie I est la Charte '
                     'canadienne des droits et libertés. Le texte français, qui a force de loi au même titre que le '
                     'texte anglais (article 57).'),
}


def folder_readme(page: dict, lang: str, key: str) -> str:
    name, about = DESCR[(lang, key)]
    act = page['acts'][key]
    if lang == 'en':
        lines = [f'# {name}', '', f'<{SOURCES[lang]}>', '',
                 f'{about} As consolidated by the Department of Justice Canada in "The Constitution Acts 1867 to '
                 f'1982" (page dated {page["date"]}). Endnote numbers are printed as on the page, e.g. "(45)"; the '
                 f'notes are in [endnotes.md](endnotes.md).', '', '| Provision | File |', '| --- | --- |']
    else:
        lines = [f'# {name}', '', f'<{SOURCES[lang]}>', '',
                 f'{about} Codifiée par le ministère de la Justice du Canada dans « Lois constitutionnelles de 1867 '
                 f'à 1982 » (page datée du {page["date"]}). Les renvois aux notes sont imprimés comme sur la page, '
                 f'p. ex. « (81) » ; les notes sont dans [endnotes.md](endnotes.md).', '',
                 '| Disposition | Fichier |', '| --- | --- |']
    for k in act['order']:
        label = act['units'][k]['label']
        if k == 'intro' and len(act['units'][k]['lines']) == 1:
            label = 'Title' if lang == 'en' else 'Titre'
        lines.append(f'| {label} | [{k}.md]({k}.md) |')
    return '\n'.join(lines) + '\n'


def act_files(page: dict, lang: str, key: str) -> dict[str, bytes]:
    base = f'constitution/{"fr/" if lang == "fr" else ""}{key}'
    act = page['acts'][key]
    out = {f'{base}/{k}.md': act['units'][k]['text'] for k in act['order']}
    out[f'{base}/endnotes.md'] = notes_md(page, act['refs'], lang)
    out[f'{base}/README.md'] = folder_readme(page, lang, key)
    return {p: t.encode('utf-8') for p, t in out.items()}


def top_readme(pages: dict, shas: dict, retrieved: str) -> str:
    en = pages['en']
    count = lambda lang, key: sum(1 for k in pages[lang]['acts'][key]['order'] if k.startswith('s-'))
    rows = [('1867/', 'Constitution Act, 1867 (30 & 31 Victoria, c. 3 (U.K.))', 'English, the only official text',
             count('en', '1867')),
            ('canada-act-1982/', 'Canada Act 1982 (U.K.), 1982, c. 11', 'English', count('en', 'canada-act-1982')),
            ('1982/', 'Constitution Act, 1982, with the Canadian Charter of Rights and Freedoms (Part I)', 'English',
             count('en', '1982')),
            ('fr/canada-act-1982/', 'Loi de 1982 sur le Canada (Schedule A, same authority: s. 3)', 'French',
             count('fr', 'canada-act-1982')),
            ('fr/1982/', 'Loi constitutionnelle de 1982 (equally authoritative: s. 57)', 'French',
             count('fr', '1982'))]
    lines = [
        '# The Constitution Acts, 1867 to 1982', '',
        'The Constitution Acts as consolidated by the Department of Justice Canada, "The Constitution Acts 1867 to '
        '1982" on the Justice Laws Website: the text in force, with every amendment the consolidation shows. Each '
        'folder holds one Act, laid out like the Acts in this repository: `intro.md` for the title and preamble, one '
        'file per section (`s-091.md`, `s-090Q.1.md`) with the headings that begin it and its marginal notes, '
        '`schedule-<n>.md` for each schedule, and `endnotes.md` for the consolidation\'s endnotes the Act refers to '
        '(their numbers are printed in the text as on the page, e.g. "(45)").', '',
        '| Folder | Act | Text | Sections |', '| --- | --- | --- | ---: |']
    lines += [f'| [{f}]({f}) | {a} | {t} | {n} |' for f, a, t, n in rows]
    lines += [
        '', '## Version', '',
        f'The consolidation page is dated {en["date"]} ("Date modified"); retrieved {retrieved}. The latest amendment '
        'it shows is section 90S.1 of the Constitution Act, 1867, added by The Saskatchewan First Act, S.S. 2023, '
        'c. 9 (endnote 114); the latest by Parliament is rule 2 of subsection 51(1), enacted by An Act to amend the '
        'Constitution Act, 1867 (electoral representation), S.C. 2022, c. 6, in force on royal assent on 23 June 2022 '
        '(endnote 27). Sections 90Q.1, 90Q.2, 90S.1 and 128Q.1 were added by Acts of Quebec and Saskatchewan that, in '
        'the endnotes\' words, aim to amend the constitution of the province under section 45 of the Constitution '
        'Act, 1982 (endnotes 113 to 115); the consolidation prints them.', '',
        'The commits are dated the day each Act came into force, at noon in Ottawa: the Constitution Act, 1867 on '
        '1 July 1867 (committed as 1970-01-01, as dates before 1970 are clamped; the true day is in the `In-force:` '
        'trailer) and the Acts of 1982 on 17 April 1982 (section 15 of the Charter came into force on 17 April 1985: '
        'section 32(2)). Each commit holds the current consolidated text, not the text as first enacted.', '',
        '## Not included', '',
        '- The French version of the Constitution Act, 1867 that the Justice Laws Website publishes: it has no '
        'official status (no French version has been enacted; see section 55 of the Constitution Act, 1982).',
        '- The other instruments in the Justice Laws "Constitutional Documents" set '
        '(<https://laws-lois.justice.gc.ca/eng/const-index.html>), among them the Acts listed in the Schedule to the '
        'Constitution Act, 1982.',
        '- Earlier versions of the text.', '',
        '## Source', '',
        'Official text from the Department of Justice Canada, Justice Laws Website:', '']
    for lang in ('en', 'fr'):
        lines.append(f'- <{SOURCES[lang]}>, sha256 `{shas[lang]}`')
    lines += ['', 'To rebuild these files and their commits: `python tools/constitution/append.py --help`.']
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------- git plumbing

def git(repo: Path, *args: str, input: bytes | None = None, env: dict | None = None) -> str:
    r = subprocess.run(['git', '-C', str(repo), '-c', f'user.name={COMMITTER[0]}', '-c', f'user.email={COMMITTER[1]}',
                        *args], input=input, capture_output=True, env={**os.environ, **(env or {})})
    if r.returncode:
        raise SystemExit(f'git {" ".join(args)}: {r.stderr.decode(errors="replace")}')
    return r.stdout.decode('utf-8')


def write_tree(repo: Path, base: str | None, files: dict[str, bytes]) -> str:
    """A tree: base (a tree sha, or None) with files (path -> bytes) added or replaced. --missing: in a blob-less
    clone the base's blobs are not local."""
    entries: dict[str, str] = {}
    if base:
        for line in git(repo, 'ls-tree', '-z', base).split('\0'):
            if line:
                meta, name = line.split('\t', 1)
                entries[name] = meta
    groups: dict[str, dict[str, bytes]] = {}
    for path, data in files.items():
        head, _, rest = path.partition('/')
        if rest:
            groups.setdefault(head, {})[rest] = data
        else:
            sha = git(repo, 'hash-object', '-w', '--stdin', input=data).strip()
            entries[head] = f'100644 blob {sha}'
    for head, sub in groups.items():
        old = entries.get(head, '').split()
        sha = write_tree(repo, old[2] if len(old) == 3 and old[1] == 'tree' else None, sub)
        entries[head] = f'040000 tree {sha}'
    spec = ''.join(f'{meta}\t{name}\0' for name, meta in entries.items())
    return git(repo, 'mktree', '-z', '--missing', input=spec.encode('utf-8')).strip()


def toronto_noon(day: str) -> str:
    d = dt.date.fromisoformat(day)
    try:
        from zoneinfo import ZoneInfo
        off = dt.datetime(d.year, d.month, d.day, 12, tzinfo=ZoneInfo('America/Toronto')).strftime('%z')
    except Exception:       # no time-zone data: Eastern Standard Time, or daylight time from the rules of each era
        y = d.year
        sundays = [dt.date(y, m, x) for m in (3, 4, 10, 11) for x in range(1, 31) if dt.date(y, m, x).weekday() == 6]
        pick = lambda m, i: [s for s in sundays if s.month == m][i]
        start, stop = ((pick(3, 1), pick(11, 0)) if y >= 2007 else (pick(4, 0), pick(10, -1)) if y >= 1987
                       else (pick(4, -1), pick(10, -1)))
        off = '-0400' if start <= d < stop else '-0500'
    return f'{day}T12:00:00{off}'


def commit(repo: Path, parent: str, files: dict[str, bytes], author: tuple[str, str], day: str, msg: str) -> str:
    tree = write_tree(repo, git(repo, 'rev-parse', f'{parent}^{{tree}}').strip(), files)
    when = toronto_noon(day)
    env = {'GIT_AUTHOR_NAME': author[0], 'GIT_AUTHOR_EMAIL': author[1], 'GIT_AUTHOR_DATE': when,
           'GIT_COMMITTER_NAME': COMMITTER[0], 'GIT_COMMITTER_EMAIL': COMMITTER[1], 'GIT_COMMITTER_DATE': when}
    return git(repo, 'commit-tree', tree, '-p', parent, input=msg.encode('utf-8'), env=env).strip()


# ---------------------------------------------------------------- main

def fetch(src: Path) -> dict[str, bytes]:
    src.mkdir(parents=True, exist_ok=True)
    out = {}
    for lang, url in SOURCES.items():
        f = src / FILES[lang]
        if not f.exists():
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (law-text archiver)'})
            with urllib.request.urlopen(req, timeout=120) as r:
                f.write_bytes(r.read())
        out[lang] = f.read_bytes()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--src', required=True, type=Path, help='folder for the downloaded pages (kept out of the repo)')
    ap.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument('--parent', default='HEAD')
    ap.add_argument('--retrieved', default=dt.date.today().isoformat(), help='day the pages were downloaded')
    ap.add_argument('--check', action='store_true', help='check the conversion only; no commits')
    a = ap.parse_args()

    raw = fetch(a.src)
    shas = {lang: hashlib.sha256(b).hexdigest() for lang, b in raw.items()}
    pages = {}
    for lang in ('en', 'fr'):
        text = raw[lang].decode('utf-8')
        pages[lang] = read_page(text, lang)
        for line in check(text, pages[lang], lang):
            print(line)
    if pages['en']['date'] != pages['fr']['date'] or not pages['en']['date']:
        raise SystemExit('the English and French pages are not of the same day')
    if a.check:
        return

    files = {(lang, key): act_files(pages[lang], lang, key) for lang, key in KEEP}
    date = pages['en']['date']
    trailers = lambda day, *urls: '\n'.join([f'In-force: {day}', *(f'Source: {u}' for u in urls),
                                            'Kind: constitution', f'Consolidation-date: {date}'])
    head = git(a.repo, 'rev-parse', '--verify', f'{a.parent}^{{commit}}').strip()

    n67 = sum(1 for p in files[('en', '1867')] if '/s-' in p)
    msg = (f'Constitution Act, 1867: consolidated text\n\n'
           f'The Constitution Act, 1867, 30 & 31 Victoria, c. 3 (U.K.), as consolidated by the Department of Justice '
           f'Canada in "The Constitution Acts 1867 to 1982" (page dated {date}): the English text, the only official '
           f'version; title and preamble, {n67} sections, 6 schedules and the endnotes they refer to.\n\n'
           f'The text is the current consolidation, with every amendment it shows; the latest is section 90S.1, added '
           f'by The Saskatchewan First Act, S.S. 2023, c. 9. The Act came into force on 1 July 1867; the commit is '
           f'dated 1970-01-01, as dates before 1970 are clamped.\n\n'
           + trailers('1867-07-01', SOURCES['en']) + '\n')
    head = commit(a.repo, head, files[('en', '1867')], ('30 & 31 Victoria, c. 3 (U.K.)', 'uk-1867-c3@laws-lois.invalid'),
                  '1970-01-01', msg)

    both = {**files[('en', 'canada-act-1982')], **files[('en', '1982')], **files[('fr', 'canada-act-1982')],
            **files[('fr', '1982')]}
    n82 = sum(1 for p in files[('en', '1982')] if '/s-' in p)
    msg = (f'Canada Act 1982 and Constitution Act, 1982: consolidated text, English and French\n\n'
           f'The Canada Act 1982 (U.K.), 1982, c. 11, and the Constitution Act, 1982 set out in its Schedule B, with '
           f'the Canadian Charter of Rights and Freedoms (Part I), as consolidated by the Department of Justice '
           f'Canada in "The Constitution Acts 1867 to 1982" (page dated {date}). English and French, both official '
           f'(Canada Act 1982, s. 3; Constitution Act, 1982, s. 57): 4 and {n82} sections, the Schedule to the '
           f'Constitution Act, 1982 and the endnotes they refer to.\n\n'
           f'The text is the current consolidation; the latest amendment it shows to the Constitution Act, 1982 is '
           f'section 16.1, added by the Constitution Amendment, 1993 (New Brunswick), SI/93-54. The Acts came into '
           f'force on 17 April 1982 (section 15 on 17 April 1985).\n\n'
           + trailers('1982-04-17', SOURCES['en'], SOURCES['fr']) + '\n')
    head = commit(a.repo, head, both, ('Canada Act 1982 (U.K.), 1982, c. 11', 'uk-1982-c11@laws-lois.invalid'),
                  '1982-04-17', msg)

    docs = {'constitution/README.md': top_readme(pages, shas, a.retrieved).encode('utf-8'),
            'tools/constitution/append.py': Path(__file__).read_bytes()}
    msg = (f'Constitution: README and tools/constitution/append.py\n\n'
           f'What constitution/ holds, its version and source, and the script that rebuilds it. No law text changes '
           f'in this commit.\n\n'
           f'In-force: {a.retrieved}\nKind: documentation\n')
    head = commit(a.repo, head, docs, COMMITTER, a.retrieved, msg)
    print(head)


if __name__ == '__main__':
    main()
