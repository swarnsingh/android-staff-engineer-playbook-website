#!/usr/bin/env python3
"""Every formula in a chapter must be rendered, and none may reach readers as raw source such as $O(N^2)$.

    python3 website/scripts/check_math.py

build.py runs this on every build. It reads the chapters and the built pages separately from the
renderer: each chapter formula must appear on its page exactly as often as in the Markdown, carrying
its original TeX, and no page may still show dollar-delimited formulas or TeX commands as text.
"""
from collections import Counter
import html.parser
import re
import sys
from pathlib import Path

import math_text

DIST = Path(__file__).resolve().parents[2] / 'website/dist'
NOT_PROSE = {'code', 'pre', 'script', 'style', 'svg', 'textarea'}
RAW = re.compile(math_text.FORMULA.pattern + r'|\\\(.+?\\\)|\\\[.+?\\\]|\\(?:frac|log|times|cdot|le|ge|leq|geq|sum|sqrt|text|approx|infty|Theta|Omega|lambda)\b', re.S)


class Prose(html.parser.HTMLParser):
    """The text readers see outside code, and the TeX recorded on each rendered formula."""

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.inside, self.text, self.rendered = [], [], []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        tex = dict(attrs).get('data-tex')
        if tex is not None:
            self.rendered.append(tex)
        if tag in NOT_PROSE:
            self.inside.append(tag)

    def handle_endtag(self, tag):
        if self.inside and self.inside[-1] == tag:
            self.inside.pop()

    def handle_data(self, data):
        if not self.inside:
            self.text.append(data)


def raw_formulas(source):
    return RAW.findall(''.join(Prose(source).text))


def chapter_formulas(markdown):
    """The TeX of each formula in a chapter, read without the Markdown parser. Code is skipped."""
    prose = re.sub(r'^( *)(```+|~~~+).*?^ *\2 *$', '', markdown, flags=re.S | re.M)
    prose = re.sub(r'(`+)(?!`).+?(?<!`)\1(?!`)', '', prose, flags=re.S)
    return [m[0].strip('$').strip() for m in math_text.FORMULA.finditer(prose)]


def problems(pages, chapters):
    """pages: {name: HTML}; chapters: {name: Markdown}."""
    out, total = [], 0
    for name, source in pages.items():
        raw = raw_formulas(source)
        if raw:
            out.append(f'{name}: {len(raw)} formulas shown as raw text. First: {raw[0]}')
        if name in chapters:
            wanted, shown = Counter(chapter_formulas(chapters[name])), Counter(Prose(source).rendered)
            total += sum(shown.values())
            for tex in sorted(set(wanted) | set(shown)):
                if wanted[tex] != shown[tex]:
                    out.append(f'{name}: ${tex}$ is in the chapter {wanted[tex]} times and on the page {shown[tex]} times')
    return out, total


def require(dist, chapters):
    """chapters: {page path: the Markdown it was built from}."""
    pages = {f.parent.relative_to(dist).as_posix(): f.read_text(encoding='utf-8') for f in sorted(Path(dist).rglob('*.html'))}
    missing = set(chapters) - set(pages)
    if missing:
        raise ValueError(f'Pages missing from the built site: {sorted(missing)[:3]}')
    wrong, total = problems(pages, chapters)
    if wrong:
        raise ValueError('Formulas are not shown correctly:\n  ' + '\n  '.join(wrong[:12]))
    print(f'Formulas: {total} rendered, 0 raw.')


if __name__ == '__main__':
    import build
    try:
        require(DIST, build.chapter_sources())
    except ValueError as error:
        sys.exit(str(error))
