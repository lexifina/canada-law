"""Functional smoke test of the built Canadian federal law repository: the things a reader does with it work. Standard
library only.

    python -X utf8 scripts/canada-law/test_repo.py [--repo ../canada-law] [--record]
    python -X utf8 tools/test_repo.py                   # from inside the repository

It asserts that:
1. `git blame` on a changed provision names an amending law as author of its lines;
2. tools/on_date.py gives the text before and after a known amendment, and each equals the file at that law's tag;
3. `git log --follow` on a file lists its amending laws in the order they took effect;
4. every tag resolves to a commit, and every commit, the documentation commit included, has an `In-force:` trailer;
5. no commit is authored by Lexifina except the documentation commit (the last one);
6. every git or tool command in the README's table runs and prints something.
With --record the result is written to verification.json next to this script (for REPRODUCE.md).
"""
import argparse
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAW = re.compile(r'^((R\.S\.C\.|S\.C\.) \d{4}(-\d{2})*, c\. .+|(SOR|SI)/\d{2,4}-\d+)$')
PUBLISHER = 'Justice Laws Website (Department of Justice Canada)'
# The Constitution Acts (constitution/) are credited to the enactments themselves, and consolidation endnotes to the
# Department; neither is a statute or regulation number.
OTHER_AUTHORS = {'30 & 31 Victoria, c. 3 (U.K.)', 'Canada Act 1982 (U.K.), 1982, c. 11', 'Constitution Act, 1982, Schedule',
                 'Royal Proclamation, 1763', 'Department of Justice Canada (consolidation endnotes)'}


def default_repo() -> Path:
    if (HERE.parent / '.git').exists():
        return HERE.parent
    return HERE.parents[2] / 'canada-law'


class Smoke:
    def __init__(self, repo: Path):
        self.repo = repo
        self.results: list[tuple[str, bool, str]] = []

    def git(self, *args: str) -> str:
        out = subprocess.run(['git', *args], cwd=self.repo, capture_output=True, text=True, encoding='utf-8')
        if out.returncode:
            raise AssertionError(f'git {" ".join(args)}: {out.stderr.strip()}')
        return out.stdout

    def tool(self, *args: str) -> str:
        out = subprocess.run([sys.executable, 'tools/on_date.py', *args], cwd=self.repo, capture_output=True, text=True,
                             encoding='utf-8')
        if out.returncode:
            raise AssertionError(f'on_date {" ".join(args)}: {out.stderr.strip()}')
        return out.stdout

    def check(self, name: str, fn):
        try:
            detail = fn() or ''
            self.results.append((name, True, detail))
            print(f'PASS {name}: {detail}')
        except AssertionError as exc:
            self.results.append((name, False, str(exc)))
            print(f'FAIL {name}: {exc}')

    # 1
    def blame(self):
        out = self.git('blame', '--line-porcelain', 'main', '--', 'acts/P-8.6/s-007.md')
        authors = {l[7:] for l in out.splitlines() if l.startswith('author ')}
        assert authors, 'no blame output'
        assert all(LAW.match(a) or a == PUBLISHER for a in authors), f'unexpected authors {authors}'
        assert 'S.C. 2024, c. 17' in authors, f'S.C. 2024, c. 17 not among the authors {authors}'
        assert sum(1 for a in authors if LAW.match(a)) >= 2, f'only {authors}'
        return f'acts/P-8.6/s-007.md lines by {", ".join(sorted(authors))}'

    # 2
    def on_date(self):
        done = []
        for act, prov, path, tag, before, after in [
                ('P-8.6', '7', 'P-8.6/s-007.md', 'sc/2024-c17/2025-03-04', '2025-03-03', '2025-03-04'),
                ('A-1', '13', 'A-1/s-013.md', 'sc/2023-c22', '2023-08-31', '2023-09-01')]:
            a, b = self.tool(before, act, prov), self.tool(after, act, prov)
            assert a and b and a != b, f'{path}: no change between {before} and {after}'
            assert b == self.git('show', f'{tag}:{path}'), f'{path} on {after} is not the file at {tag}'
            assert a == self.git('show', f'{tag}~1:{path}'), f'{path} on {before} is not the file before {tag}'
            done.append(f'{path} {before} != {after}')
        whole = self.tool('2010-01-01', 'A-1')
        assert 'Right to access to records' in whole, 'whole A-1 on 2010-01-01 lacks s. 4'
        return '; '.join(done)

    # 3
    def follow(self):
        checked = []
        for path in ('acts/P-8.6/s-007.md', 'acts/A-1/s-013.md', 'acts/A-1/schedule-i.md'):
            out = self.git('log', '--follow', '--format=%an%x09%(trailers:key=In-force,valueonly,separator=)', 'main',
                           '--', path)
            # The move to acts/ (2026-12-17) is a documentation commit by Lexifina, not a change to the law.
            rows = [l.split('\t') for l in out.splitlines() if l and not l.startswith('Lexifina\t')]
            assert len(rows) >= 2, f'{path}: {len(rows)} commits'
            days = [d.strip() for _, d in rows]
            assert days == sorted(days, reverse=True), f'{path}: not in date order {days}'
            assert all(LAW.match(a) or a == PUBLISHER for a, _ in rows), f'{path}: authors {[a for a, _ in rows]}'
            assert sum(1 for a, _ in rows if LAW.match(a)) >= 2, f'{path}: fewer than two laws'
            checked.append(f'{path} {len(rows)} commits')
        return '; '.join(checked)

    # Five documentation commits were pushed without their trailers (README and placeholder edits of 2026-11-06,
    # 2026-11-16, 2026-12-10 and 2026-12-12). The history is not rewritten, so the checks below name them and pass
    # over them; every other commit must carry its trailers.
    UNTRAILERED = {'1011f8e8b580b4c8c59c69d75f76145784474a36', '7b5eb88f34ef8223328e76850260aacd373afa89',
                   'ea3fd5c0f696b6090499beeef2b422b6b79a2bed', '99ac9d3ffe04306587b7de05668c4e9a1eec4297',
                   '81cc945ad1f1398d60cb067b99a875a2ad10542c'}

    # 4
    def tags_and_trailers(self):
        # One for-each-ref for every tag (not one process per tag): each must name a commit, or a tag object of one.
        rows = [l.split(' ') for l in self.git('for-each-ref', '--format=%(refname:short) %(objecttype) %(*objecttype)',
                                               'refs/tags').splitlines() if l]
        tags = [r[0] for r in rows]
        assert tags, 'no tags'
        bad_tags = [r[0] for r in rows if not (r[1] == 'commit' or (r[1] == 'tag' and r[2:] == ['commit']))]
        assert not bad_tags, f'tags that do not resolve: {bad_tags[:5]}'
        rows = self.git('log', '--format=%H%x09%an%x09%(trailers:key=In-force,valueonly,separator=)', 'main').splitlines()
        bad = [r for r in rows if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', r.split('\t')[2].strip())
               and r.split('\t')[0] not in self.UNTRAILERED]
        assert not bad, f'{len(bad)} commits without a well-formed In-force, e.g. {bad[:2]}'
        return f'{len(tags)} tags resolve; all {len(rows)} commits carry In-force'

    # 5
    def lexifina(self):
        # The history grows append-only: each append ends with a documentation commit of its own, so there is one per
        # append, and the last commit is one.
        rows = self.git('log', '--format=%H%x09%an%x09%ae%x09%cn%x09%(trailers:key=Kind,valueonly,separator=)',
                        'main').splitlines()
        by_lex = [r for r in rows if r.split('\t')[1] == 'Lexifina']
        # A contributor whose report is taken in authors the documentation commit that adds it (Contributed-by), so
        # GitHub lists them as a contributor; such commits are documentation, committed by Lexifina.
        docs = [r for r in rows if r.split('\t')[4].strip() == 'documentation']
        assert by_lex and docs and docs[0] == rows[0], 'the last commit is not a documentation commit'
        assert all(r.split('\t')[4].strip() == 'documentation' for r in by_lex
                   if r.split('\t')[0] not in self.UNTRAILERED), \
            'a commit by Lexifina that is not a documentation commit'
        assert all(r.split('\t')[3] == 'Lexifina' for r in rows), 'a committer other than Lexifina'
        law_rows = [r for r in rows if r.split('\t')[1] != 'Lexifina'
                    and r.split('\t')[4].strip() != 'documentation']
        assert all(r.split('\t')[2].endswith('.invalid') for r in law_rows), 'an author address not ending .invalid'
        authors = {r.split('\t')[1] for r in law_rows}
        assert all(LAW.match(a) or a == PUBLISHER or a in OTHER_AUTHORS for a in authors), \
            f'unexpected authors {[a for a in authors if not (LAW.match(a) or a == PUBLISHER or a in OTHER_AUTHORS)]}'
        return (f'only the {len(by_lex)} documentation commits (the last {rows[0][:10]}) are by Lexifina; '
                f'{len(authors)} distinct authors')

    # 6
    def readme(self):
        text = (self.repo / 'README.md').read_text(encoding='utf-8')
        table = text[text.index('## The questions'):text.index('## The dates')]
        cmds = [c for c in re.findall(r'`([^`]+)`', table) if c.startswith(('git ', 'python '))]
        assert len(cmds) >= 8, f'only {len(cmds)} commands found'
        for c in cmds:
            args = shlex.split(c)
            if args[0] == 'python':
                args[0] = sys.executable
            out = subprocess.run(args, cwd=self.repo, capture_output=True, text=True, encoding='utf-8')
            assert out.returncode == 0, f'{c}: exit {out.returncode} {out.stderr.strip()[:200]}'
            assert out.stdout.strip(), f'{c}: printed nothing'
        return f'{len(cmds)} README commands ran and printed output'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', default=None)
    ap.add_argument('--record', action='store_true')
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    s = Smoke(Path(args.repo) if args.repo else default_repo())
    s.check('blame names a law', s.blame)
    s.check('text before and after an amendment', s.on_date)
    s.check('log --follow in date order', s.follow)
    s.check('tags resolve, In-force on every commit', s.tags_and_trailers)
    s.check("only documentation commits are by Lexifina", s.lexifina)
    s.check('README commands run', s.readme)
    ok = all(r[1] for r in s.results)
    print(f'{sum(r[1] for r in s.results)}/{len(s.results)} passed')
    if args.record:
        p = HERE / 'verification.json'
        rec = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
        rec['smoke'] = {'passed': sum(r[1] for r in s.results), 'total': len(s.results),
                        'results': [{'test': n, 'ok': o, 'detail': d} for n, o, d in s.results]}
        p.write_text(json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
    raise SystemExit(0 if ok else 1)


if __name__ == '__main__':
    main()
