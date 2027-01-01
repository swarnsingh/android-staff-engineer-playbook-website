"""Render the small set of formulas the chapters use, such as $O(N^2)$, as plain HTML at build time.

Chapters write formulas in TeX between dollar signs. The site needs powers, fractions and a few symbols,
so this needs no library, font or script, and works in every browser. An unknown command stops the build
instead of showing readers something wrong: add it to SYMBOLS or WORDS, with a test.
"""
from html import escape
import re

# A closing dollar follows a non-space and is not followed by a digit, so prices such as "$5 to $3" do not match.
FORMULA = re.compile(r'\$\$.+?\$\$|(?<![\w$\\])\$(?=[^\s$])[^$\n]{0,120}?(?<=[^\s$])\$(?![\w$])', re.S)
TOKEN = re.compile(r'\\[A-Za-z]+|\\[%$&#_]|\d[\d,]*(?:\.\d+)?|[A-Za-z]|[-+=<>()!%,.^{}]|\s+')
SYMBOLS = {r'\times': '×', r'\ge': '≥', r'\le': '≤', r'\Theta': 'Θ', r'\lambda': 'λ'}
WORDS = {r'\log': 'log'}
BINARY = {'×', '+', '−', '=', '<', '>', '≥', '≤'}
SPACE = '\u00a0'  # keeps a short formula on one line


class Formula:
    def __init__(self, tex):
        self.tex, self.at = tex, 0
        self.html, self.words = self.row(end=None)

    def fail(self, why):
        raise ValueError(f'Unsupported formula ${self.tex}$: {why} (see math_text.py)')

    def next(self, skip_space=True):
        while self.at < len(self.tex):
            match = TOKEN.match(self.tex, self.at)
            if not match:
                self.fail(f'{self.tex[self.at]!r}')
            self.at = match.end()
            if not (skip_space and match[0].isspace()):
                return match[0]
        return None

    def group(self):
        """The HTML and reading text of {…}, or of the single symbol that follows a command."""
        token = self.next()
        if token == '{':
            return self.row(end='}')
        if token is None or token in '}^':
            self.fail('a value is missing')
        return self.atom(token)

    def text(self):
        match = re.compile(r'\s*\{([^{}\\]*)\}').match(self.tex, self.at)
        if not match:
            self.fail(r'\text needs plain words in braces')
        self.at = match.end()
        return escape(match[1]), match[1]

    def atom(self, token):
        if token == r'\text':
            return self.text()
        if token == r'\frac':
            (top, top_words), (bottom, bottom_words) = self.group(), self.group()
            return (f'<span class="formula-fraction"><span>{top}</span><span>{bottom}</span></span>', f'({top_words}) / ({bottom_words})')
        if token in SYMBOLS:
            return (SYMBOLS[token],) * 2
        if token in WORDS:
            return (WORDS[token],) * 2
        if re.fullmatch(r'\\[%$&#_]', token):
            return escape(token[1]), token[1]
        if token.startswith('\\'):
            self.fail(f'unknown command {token}')
        if token.isalpha():
            return f'<i>{token}</i>', token
        if token == '-':
            return ('−',) * 2
        return escape(token), token

    def row(self, end):
        html, words, before = '', '', None
        while True:
            token = self.next()
            if token is None or token == end:
                if token != end:
                    self.fail('a brace is not closed')
                return html, words
            if token == '}' or token == '{':
                self.fail('unexpected brace')
            if token == '^':
                if before is None:
                    self.fail('a power has no base')
                power, power_words = self.group()
                html += f'<sup>{power}</sup>'
                words += f'^{power_words}' if len(power_words) == 1 else f'^({power_words})'
                continue
            piece, piece_words = self.atom(token)
            if piece in BINARY or piece_words in BINARY:
                # A space on both sides, except before an opening sign ("> 80%") and around a negative number ("= −1").
                starts = before is None or before == '('
                gap = '' if starts else SPACE
                html, words = html.rstrip(SPACE + ' ') + gap, words.rstrip() + (' ' if gap else '')
                after = '' if piece_words in '−+' and (starts or before in BINARY) else SPACE
                html, words = html + piece + after, words + piece_words + (' ' if after else '')
            else:
                if token in WORDS and before is not None and before not in '(':
                    html, words = html.rstrip(SPACE) + SPACE, words.rstrip() + ' '
                html, words = html + piece, words + piece_words
                if token in WORDS:
                    html, words = html + SPACE, words + ' '
            before = piece_words

    def markup(self, display):
        html = self.html.strip(SPACE + ' ')
        label = re.sub(r'\s+', ' ', self.words).strip()
        kind = 'formula formula-display' if display else 'formula'
        return f'<span class="{kind}" role="math" aria-label="{escape(label)}" data-tex="{escape(self.tex)}">{html}</span>'


def render(source):
    """HTML for one formula, given with its dollar signs."""
    display = source.startswith('$$')
    return Formula(source.strip('$').strip()).markup(display)


def rule(state, silent):
    """markdown-it inline rule. It runs before backslash escapes and emphasis, so TeX reaches the renderer unchanged."""
    if state.src[state.pos] != '$':
        return False
    match = FORMULA.match(state.src, state.pos)
    if not match:
        return False
    if not silent:
        state.push('formula', '', 0).content = match[0]
    state.pos = match.end()
    return True


def install(markdown):
    markdown.inline.ruler.before('escape', 'formula', rule)
    markdown.renderer.rules['formula'] = lambda tokens, index, options, env: render(tokens[index].content)
    return markdown
