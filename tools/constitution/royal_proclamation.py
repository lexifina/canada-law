"""The Royal Proclamation of 7 October 1763, named by s. 25(a) of the Canadian Charter of Rights and Freedoms,
appended as constitution/royal-proclamation-1763/text.md (+ README.md).

    python tools/constitution/royal_proclamation.py --src DIR [--commit]

Source: Crown-Indigenous Relations and Northern Affairs Canada, "The Royal Proclamation of 1763"
(https://www.rcaanc-cirnac.gc.ca/eng/1370355181092), whose text is derived from the King's Printer edition (Mark
Baskett, London, 1763); the page notes that the French translation in the appendices to the Revised Statutes of
Canada, 1985 contains errors, so only the English text is kept. The text runs from "1763, OCTOBER 7." to the
printer's line; each paragraph of the page is one paragraph of text.md. Standard library only.
"""
import argparse, hashlib, html, os, re, subprocess, urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
URL = 'https://www.rcaanc-cirnac.gc.ca/eng/1370355181092'


def paragraphs(t):
    m = t[t.find('<main'):t.find('</main>')]
    i = m.rfind('<p', 0, m.find('1763, OCTOBER 7'))
    j = m.find('</section>', i)
    ps = [re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', x))).replace('\xa0', ' ').strip()
          for x in re.findall(r'<p[^>]*>(.*?)</p>', m[i:j], re.S)]
    return [x for x in ps if x]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--commit', action='store_true')
    a = ap.parse_args()
    path = os.path.join(a.src, 'royal-proclamation-1763.html')
    if not os.path.exists(path):
        with urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60) as r:
            open(path, 'wb').write(r.read())
    raw = open(path, 'rb').read()
    ps = paragraphs(raw.decode('utf-8'))
    assert ps[0].startswith('1763, OCTOBER 7') and ps[-1].startswith('London: Printed by Mark Baskett'), (ps[0], ps[-1])
    folder = os.path.join(ROOT, 'constitution', 'royal-proclamation-1763')
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, 'text.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# The Royal Proclamation, 7 October 1763\n\n' + '\n\n'.join(ps) + '\n')
    with open(os.path.join(folder, 'README.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# The Royal Proclamation of 7 October 1763\n\n'
                'Named by section 25(a) of the Canadian Charter of Rights and Freedoms (Constitution Act, 1982): the '
                'Charter does not abrogate or derogate from rights or freedoms "that have been recognized by the Royal '
                'Proclamation of October 7, 1763". English text from the King\'s Printer edition (London, 1763), as '
                'reproduced by Crown-Indigenous Relations and Northern Affairs Canada.\n\n'
                '- Source: <%s> (sha256 `%s`)\n- Paragraphs: %d\n- Text: [text.md](text.md)\n'
                % (URL, hashlib.sha256(raw).hexdigest(), len(ps)))
    print(len(ps), 'paragraphs')
    if a.commit:
        env = dict(os.environ, GIT_AUTHOR_NAME='Royal Proclamation, 1763', GIT_AUTHOR_EMAIL='royal-proclamation-1763@rcaanc-cirnac.gc.ca.invalid',
                   GIT_AUTHOR_DATE='1970-01-01T12:00:00+0000', GIT_COMMITTER_NAME='Lexifina',
                   GIT_COMMITTER_EMAIL='canada-law@lexifina.com')
        env.pop('GIT_COMMITTER_DATE', None)
        msg = ('Royal Proclamation of 7 October 1763 (named by Charter s. 25(a))\n\nEnglish text of the King\'s Printer '
               'edition, %d paragraphs, as reproduced by Crown-Indigenous Relations and Northern Affairs Canada.\n\n'
               'In-force: 1763-10-07\nSource: %s\nKind: reference\n'
               'Date-note: author date clamped to 1970-01-01; true date 1763-10-07\n' % (len(ps), URL))
        git = ['git', '-C', ROOT, '-c', 'user.name=Lexifina', '-c', 'user.email=canada-law@lexifina.com']
        subprocess.run(git + ['add', '--sparse', 'constitution/royal-proclamation-1763', 'tools/constitution/royal_proclamation.py'], check=True)
        subprocess.run(git + ['commit', '-q', '-m', msg], check=True, env=env)


if __name__ == '__main__':
    main()
