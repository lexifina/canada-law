"""Status of provisions of the Constitution Act, 1867: constitution/1867/notes.json, from the consolidation's endnotes.

    python tools/constitution/notes_1867.py [--commit]

Reads constitution/1867/s-NNN.md and constitution/1867/endnotes.md (the Department of Justice Canada's endnotes, as
already held) and lists every provision whose endnote says it was repealed ("Repealed by ...", "..., repealed by ...")
or is spent ("Spent. ..."). "Probably spent" endnotes are listed under "notes", not as a status. The date is given
only where the endnote names the Constitution Act, 1982 (in force 1982-04-17); otherwise it is left empty, as the
endnotes give no day. Adds one line about the file to constitution/1867/README.md. Standard library only.
"""
import glob, json, os, re, subprocess, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
D = os.path.join(ROOT, 'constitution', '1867')
SRC = 'https://laws-lois.justice.gc.ca/eng/Const/FullText.html'
LINE = ('Status of provisions (repealed, spent) from the endnotes: [notes.json](notes.json).')


def main():
    notes = open(os.path.join(D, 'endnotes.md'), encoding='utf-8').read()
    first = {int(m.group(1)): m.group(2).strip() for m in re.finditer(r'## \((\d+)\)\n\n(.*?)\n', notes)}
    status, other = [], []
    for f in sorted(glob.glob(os.path.join(D, 's-*.md'))):
        sec = os.path.basename(f)[2:-3].lstrip('0')
        text = open(f, encoding='utf-8').read()
        for line in text.split('\n'):
            for n in map(int, re.findall(r'\((\d+)\)', line)):
                e = first.get(n, '')
                where = 'section %s' % sec
                m = re.match(r'-\s*(\d+\.)', line.strip())
                if m and not line.lstrip('# ').startswith(sec):
                    where += ', class %s' % m.group(1).rstrip('.')
                if re.match(r'(Section [^,]+, )?[Rr]epealed by|Class \d+ was repealed by|.*were repealed by', e) and 'Repealed' in line:
                    by = re.search(r'repealed by (?:the )?(.+?)(?:, read|\. The|\. That|\. As|\.$)', e, re.I)
                    status.append({'provision': where, 'state': 'repealed', 'by': by.group(1) if by else e,
                                   'date': '1982-04-17' if 'Constitution Act, 1982' in (by.group(1) if by else e) else '',
                                   'source': SRC, 'endnote': n})
                elif e.startswith('Spent.'):
                    status.append({'provision': where, 'state': 'spent', 'by': e, 'date': '', 'source': SRC, 'endnote': n})
                elif e.startswith('Probably spent.'):
                    other.append({'provision': where, 'note': e, 'source': SRC})
    seen, uniq = set(), []
    for s in status:
        k = (s['provision'], s['endnote'])
        if k not in seen:
            seen.add(k); uniq.append(s)
    with open(os.path.join(D, 'notes.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps({'status': uniq, 'notes': other}, ensure_ascii=False, indent=2) + '\n')
    r = open(os.path.join(D, 'README.md'), encoding='utf-8').read()
    if LINE not in r:
        with open(os.path.join(D, 'README.md'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(r.rstrip('\n') + '\n\n' + LINE + '\n')
    print(len(uniq), 'status,', len(other), 'notes')
    if '--commit' in sys.argv:
        env = dict(os.environ, GIT_AUTHOR_NAME='Department of Justice Canada (consolidation endnotes)',
                   GIT_AUTHOR_EMAIL='endnotes@laws-lois.justice.gc.ca.invalid', GIT_AUTHOR_DATE='1982-04-17T12:00:00-0500',
                   GIT_COMMITTER_NAME='Lexifina', GIT_COMMITTER_EMAIL='canada-law@lexifina.com')
        env.pop('GIT_COMMITTER_DATE', None)
        msg = ('Constitution Act, 1867: status of repealed and spent provisions (notes.json)\n\n%d provisions marked '
               'repealed or spent by the consolidation\'s endnotes; %d marked "probably spent" kept as notes.\n\n'
               'In-force: 1982-04-17\nSource: %s\nKind: documentation\n' % (len(uniq), len(other), SRC))
        git = ['git', '-C', ROOT, '-c', 'user.name=Lexifina', '-c', 'user.email=canada-law@lexifina.com']
        subprocess.run(git + ['add', '--sparse', 'constitution/1867/notes.json', 'constitution/1867/README.md',
                              'tools/constitution/notes_1867.py'], check=True)
        subprocess.run(git + ['commit', '-q', '-m', msg], check=True, env=env)


if __name__ == '__main__':
    main()
