"""Items 2 to 30 of the Schedule to the Constitution Act, 1982 ("Modernization of the Constitution"), appended under
constitution/schedule/.

    python tools/constitution/schedule.py --src DIR [--commit]

Section 52(2)(b) of the Constitution Act, 1982 makes the Acts and orders listed in its Schedule part of the
Constitution of Canada. Item 1 (the Constitution Act, 1867) is in constitution/1867/. This script reads, downloading
them into DIR first if missing, the Department of Justice Canada's "Constitutional Documents" pages for enactments
2 to 30 (https://www.justice.gc.ca/eng/rp-pr/csj-sjc/constitution/lawreg-loireg/p1tN1.html and every page p1tNk.html
of the same enactment linked from it: next pages and annexes) and writes, for each item,
constitution/schedule/NN-<name>/text.md (the text in page order: headings, paragraphs, numbered list items with
their numbers) and README.md (title, citation, date printed on the instrument, source pages and their sha256).
These are the texts as enacted or made, as printed by the Department; later amendments and repeals are those noted
in column II of the Schedule and in the consolidation's endnotes (constitution/1982/schedule.md).

With --commit it makes one commit (author date 1982-04-17, noon Ottawa: the day the Schedule took effect).
Standard library only.
"""
import argparse, hashlib, html, os, re, subprocess, time, urllib.request
from html.parser import HTMLParser

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
BASE = 'https://www.justice.gc.ca/eng/rp-pr/csj-sjc/constitution/lawreg-loireg/'


class Blocks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.buf, self.kind, self.ols, self.skip = [], None, None, [], 0

    def flush(self):
        if self.buf is not None:
            txt = re.sub(r'\s+', ' ', ''.join(self.buf).replace('\xa0', ' ')).strip()
            if txt:
                self.out.append((self.kind, txt))
        self.buf = None

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == 'ul' and re.search(r'pager|horizontalList', a.get('class') or ''):
            self.skip += 1
        elif tag == 'ul' and self.skip:
            self.skip += 1
        if self.skip:
            return
        if tag in ('h2', 'h3', 'h4', 'h5', 'p', 'dt', 'dd', 'td', 'th'):
            self.flush(); self.buf, self.kind = [], tag
        elif tag == 'ol':
            self.flush(); self.ols.append(0)
        elif tag == 'li':
            self.flush()
            lab = ''
            if self.ols:
                self.ols[-1] += 1; lab = '%d. ' % self.ols[-1]
            self.buf, self.kind = [lab], 'li'
        elif tag == 'br' and self.buf is not None:
            self.buf.append(' ')

    def handle_endtag(self, tag):
        if tag == 'ul' and self.skip:
            self.skip -= 1; return
        if self.skip:
            return
        if tag in ('h2', 'h3', 'h4', 'h5', 'p', 'li', 'dt', 'dd', 'td', 'th'):
            self.flush()
            if tag in ('p', 'dd', 'td', 'th') and self.kind == 'li' and False:
                pass
        elif tag == 'ol':
            self.flush()
            if self.ols:
                self.ols.pop()

    def handle_data(self, d):
        if not self.skip and self.buf is not None:
            self.buf.append(d)


def body(t):
    """The part of a page that carries the instrument: from its first heading to the end of the content block, less
    the navigation lists and the "Table of Contents" paragraphs."""
    m = t[t.find('<main'):t.find('</main>')]
    a = min(x for x in (m.find('<h2'), m.find('<h3'), m.find('<p')) if x >= 0)
    b = m.find('<div class="clearfix"')
    m = m[a:b if b > 0 else len(m)]
    return re.sub(r'<p[^>]*>\s*<strong>\s*<a href="index.html">Table of Contents</a>\s*</strong>\s*</p>', '', m)


def get(src, page):
    path = os.path.join(src, page)
    if not os.path.exists(path):
        with urllib.request.urlopen(urllib.request.Request(BASE + page, headers={'User-Agent': 'Mozilla/5.0'}),
                                    timeout=60) as r:
            open(path, 'wb').write(r.read())
        time.sleep(0.5)
    return open(path, 'rb').read()


def pages(src, n):
    """All pages of enactment n: p1t<n>1.html and every p1t<n><k>.html linked from those (Next Page, Part 2 ...)."""
    todo, seen, out = ['p1t%d1.html' % n], set(), []
    while todo:
        page = todo.pop(0)
        if page in seen:
            continue
        seen.add(page)
        raw = get(src, page)
        out.append((page, raw))
        for m in re.finditer(r'href="(p1t%d(\d)\.html)"' % n, raw.decode('utf-8')):
            todo.append(m.group(1))
    return sorted(out, key=lambda x: int(re.search(r'(\d)\.html', x[0]).group(1)))


# Folder names: the item's name in column III of the Schedule (its citation as renamed in 1982), or for items not
# renamed the name in column I.
SLUGS = {2: 'manitoba-act-1870', 3: 'rupert-s-land-and-north-western-territory-order',
         4: 'british-columbia-terms-of-union', 5: 'constitution-act-1871', 6: 'prince-edward-island-terms-of-union',
         7: 'parliament-of-canada-act-1875', 8: 'adjacent-territories-order', 9: 'constitution-act-1886',
         10: 'canada-ontario-boundary-act-1889', 11: 'canadian-speaker-appointment-of-deputy-act-1895',
         12: 'alberta-act', 13: 'saskatchewan-act', 14: 'constitution-act-1907', 15: 'constitution-act-1915',
         16: 'constitution-act-1930', 17: 'statute-of-westminster-1931', 18: 'constitution-act-1940',
         19: 'british-north-america-act-1943', 20: 'british-north-america-act-1946', 21: 'newfoundland-act',
         22: 'british-north-america-no-2-act-1949', 23: 'british-north-america-act-1951',
         24: 'british-north-america-act-1952', 25: 'constitution-act-1960', 26: 'constitution-act-1964',
         27: 'constitution-act-1965', 28: 'constitution-act-1974', 29: 'constitution-act-no-1-1975',
         30: 'constitution-act-no-2-1975'}


def build(src, n):
    ps = pages(src, n)
    blocks = []
    for _, raw in ps:
        p = Blocks(); p.feed(body(raw.decode('utf-8'))); p.flush()
        blocks += p.out
    title = blocks[0][1]
    first = ' '.join(x for _, x in blocks[:6])
    d = re.search(r'\[([^\]]{6,40}?\d{4})\.?\]', first) or re.search(r'\d+\w* day of \w+,? \d{4}', first)
    printed = (d.group(1) if d and d.lastindex else d.group(0)) if d else ''
    folder = os.path.join(ROOT, 'constitution', 'schedule', '%02d-%s' % (n, SLUGS[n]))
    lines, pending = [], ''
    for kind, txt in blocks:
        if kind == 'li' and re.fullmatch(r'\d+\.', txt):
            pending = txt + ' '  # a numbered item whose text is in the paragraphs inside it
            continue
        txt, pending = pending + txt, ''
        if kind in ('h2', 'h3', 'h4', 'h5'):
            lines.append('%s %s' % ('#' * (int(kind[1]) - 1), txt))
        else:
            lines.append(txt)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, 'text.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n\n'.join(lines) + '\n')
    readme = ['# %s' % title, '',
              'Item %d of the Schedule to the Constitution Act, 1982 (s. 52(2)(b)): part of the Constitution of Canada. '
              'Text as enacted or made, as printed by the Department of Justice Canada in its "Constitutional '
              'Documents"; for later amendments and repeals see column II of the Schedule '
              '([../../1982/schedule.md](../../1982/schedule.md)).' % n, '']
    if printed:
        readme += ['- Date printed on the instrument: %s' % printed]
    readme += ['- Source: ' + ', '.join('<%s%s> (sha256 `%s`)' % (BASE, pg, hashlib.sha256(raw).hexdigest())
                                       for pg, raw in ps),
               '- Text: [text.md](text.md)']
    with open(os.path.join(folder, 'README.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(readme) + '\n')
    return folder, title, printed, len(blocks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--commit', action='store_true')
    a = ap.parse_args()
    os.makedirs(a.src, exist_ok=True)
    rows = []
    for n in range(2, 31):
        folder, title, printed, k = build(a.src, n)
        rows.append('| %d | [%s](%s/text.md) | %s |' % (n, title, os.path.basename(folder), printed))
        print(n, os.path.basename(folder), k, printed)
    idx = ['# Schedule to the Constitution Act, 1982: items 2 to 30', '',
           'The Acts and orders that s. 52(2)(b) of the Constitution Act, 1982 makes part of the Constitution of '
           'Canada, besides item 1 (constitution/1867/). Texts as enacted or made, from the Department of Justice '
           'Canada\'s "Constitutional Documents" (%sindex.html).' % BASE, '',
           '| Item | Instrument | Date printed |', '| ---: | --- | --- |'] + rows
    with open(os.path.join(ROOT, 'constitution', 'schedule', 'README.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(idx) + '\n')
    if a.commit:
        env = dict(os.environ, GIT_AUTHOR_NAME='Constitution Act, 1982, Schedule',
                   GIT_AUTHOR_EMAIL='constitution-act-1982-schedule@justice.gc.ca.invalid',
                   GIT_AUTHOR_DATE='1982-04-17T12:00:00-0500',
                   GIT_COMMITTER_NAME='Lexifina', GIT_COMMITTER_EMAIL='canada-law@lexifina.com')
        env.pop('GIT_COMMITTER_DATE', None)
        msg = ('Constitution Act, 1982, Schedule: items 2 to 30\n\nThe 29 Acts and orders listed in the Schedule to the '
               'Constitution Act, 1982 (s. 52(2)(b)) after the Constitution Act, 1867, as enacted or made, from the '
               'Department of Justice Canada\'s Constitutional Documents.\n\nIn-force: 1982-04-17\nSource: %sindex.html\n'
               'Kind: constitution\n' % BASE)
        git = ['git', '-C', ROOT, '-c', 'user.name=Lexifina', '-c', 'user.email=canada-law@lexifina.com']
        subprocess.run(git + ['add', '--sparse', 'constitution/schedule', 'tools/constitution/schedule.py'], check=True)
        subprocess.run(git + ['commit', '-q', '-m', msg], check=True, env=env)


if __name__ == '__main__':
    main()
