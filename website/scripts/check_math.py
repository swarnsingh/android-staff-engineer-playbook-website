#!/usr/bin/env python3
"""Find formulas that readers see as raw source, such as $O(N^2)$, because the site has no math rendering yet.

    python3 website/scripts/check_math.py

OPEN lists the pages where this is a known, unfixed problem. build.py fails when a formula appears on any
other page or a count changes, so the problem cannot spread unnoticed and a fix must shorten this list.
"""
import html.parser
import re
import sys
from pathlib import Path

DIST = Path(__file__).resolve().parents[2] / 'website/dist'
OPEN = {
    'computer-science/graphs': 4,
    'computer-science/hashing': 1,
    'engineering-fundamentals/complexity-analysis': 82,
    'engineering-fundamentals/immutability': 1,
    'engineering-fundamentals/latency-vs-throughput': 2,
    'observability/error-budgets': 3,
    'observability/slis': 3,
    'observability/slos': 1,
}
NOT_PROSE = {'code', 'pre', 'script', 'style', 'svg', 'textarea', 'math'}
# A closing dollar follows a non-space and is not followed by a digit, so prices such as "$5 to $3" do not match.
FORMULA = re.compile(r'\$\$.+?\$\$|(?<![\w$\\])\$(?=[^\s$])[^$\n]{0,80}?(?<=[^\s$])\$(?![\w$])|\\\(.+?\\\)|\\\[.+?\\\]'
                     r'|\\(?:frac|log|times|cdot|le|ge|sum|sqrt|text|approx|infty|Theta|Omega)\b', re.S)


class Prose(html.parser.HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.inside, self.text = [], []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in NOT_PROSE:
            self.inside.append(tag)

    def handle_endtag(self, tag):
        if self.inside and self.inside[-1] == tag:
            self.inside.pop()

    def handle_data(self, data):
        if not self.inside:
            self.text.append(data)


def formulas(source):
    return FORMULA.findall(''.join(Prose(source).text))


def scan(dist=DIST):
    found = {f.parent.relative_to(dist).as_posix(): formulas(f.read_text(encoding='utf-8')) for f in sorted(Path(dist).rglob('*.html'))}
    return {page: items for page, items in found.items() if items}


def problems(found, known=None):
    known = OPEN if known is None else known
    out = []
    for page in sorted(set(found) | set(known)):
        now, before = len(found.get(page, [])), known.get(page, 0)
        if now > before:
            out.append(f'{page}: {now} raw formulas, {before} known. First: {found[page][0]}')
        elif now < before:
            out.append(f'{page}: {now} raw formulas, {before} listed. Update OPEN in check_math.py')
    return out


def require(dist=DIST):
    found = scan(dist)
    wrong = problems(found)
    if wrong:
        raise ValueError('Raw formulas changed:\n  ' + '\n  '.join(wrong))
    if found:
        print(f'OPEN: {sum(map(len, found.values()))} formulas on {len(found)} pages still show as raw text such as $O(N^2)$ (check_math.py).')


if __name__ == '__main__':
    for page, items in scan().items():
        print(f'{len(items):4d}  {page}: {", ".join(sorted(set(items))[:6])}')
    wrong = problems(scan())
    print('\n'.join(wrong) or 'No change from the known list.')
    sys.exit(1 if wrong else 0)
