"""Chapter formulas must render correctly, and nothing may be shown raw, lost or changed."""
import unittest

from markdown_it import MarkdownIt

import build
import math_text
from check_math import chapter_formulas, problems, raw_formulas

NBSP = '\u00a0'


def inner(tex):
    return math_text.render(f'${tex}$').split('>', 1)[1].removesuffix('</span>').replace(NBSP, ' ')


def label(tex):
    return math_text.render(f'${tex}$').split('aria-label="')[1].split('"')[0]


class RenderTest(unittest.TestCase):
    def test_every_form_the_chapters_use(self):
        fraction = '<span class="formula-fraction"><span>Good Events</span><span>Valid Events</span></span>'
        for tex, html in {
            'N': '<i>N</i>', 'O(1)': '<i>O</i>(1)', 'O(N^2)': '<i>O</i>(<i>N</i><sup>2</sup>)', 'O(2^N)': '<i>O</i>(2<sup><i>N</i></sup>)',
            'O(N!)': '<i>O</i>(<i>N</i>!)', 'N=10': '<i>N</i> = 10', 'O(V + E)': '<i>O</i>(<i>V</i> + <i>E</i>)',
            r'O(\log N)': '<i>O</i>(log <i>N</i>)', r'O(N \log N)': '<i>O</i>(<i>N</i> log <i>N</i>)', r'\Theta(N^2)': 'Θ(<i>N</i><sup>2</sup>)',
            r'1000 \times N': '1000 × <i>N</i>', r'L = \lambda \times W': '<i>L</i> = λ × <i>W</i>', r'\le': '≤', r'\ge': '≥',
            r'> 80\%': '&gt; 80%', r'< 2\text{s}': '&lt; 2s', r'100\% - \text{SLO} = \text{Error Budget}': '100% − SLO = Error Budget',
            r'10,000,000 \times 0.001 = 10,000 \text{ allowed}': '10,000,000 × 0.001 = 10,000 allowed',
            r'\text{SLI} = \frac{\text{Good Events}}{\text{Valid Events}} \times 100': f'SLI = {fraction} × 100',
        }.items():
            with self.subTest(tex):
                self.assertEqual(inner(tex), html)

    def test_negative_numbers_are_not_spaced_like_subtraction(self):
        for tex, html in {'-1': '−1', 'N = -1': '<i>N</i> = −1', r'2 \times -1': '2 × −1', '(-1)': '(−1)', 'N - 1': '<i>N</i> − 1'}.items():
            with self.subTest(tex):
                self.assertEqual(inner(tex), html)

    def test_reading_text_keeps_powers_and_fractions_clear(self):
        self.assertEqual(label('O(N^2)'), 'O(N^2)')
        self.assertEqual(label('2^{N+1}'), '2^(N + 1)')
        self.assertEqual(label(r'\frac{\text{Good}}{\text{All}} \times 100'), '(Good) / (All) × 100')

    def test_the_original_is_recorded_and_display_formulas_are_marked(self):
        html = math_text.render(r'$$ \text{a} < 2 $$')
        self.assertIn(r'data-tex="\text{a} &lt; 2"', html)
        self.assertIn('class="formula formula-display"', html)

    def test_anything_unknown_stops_the_build(self):
        for tex in (r'\sqrt{N}', r'x_1', r'\frac{1}', '^2', r'\text{a', '{N', 'N}', r'\text{\log}', '2^', 'N ~ 1'):
            with self.subTest(tex), self.assertRaisesRegex(ValueError, 'Unsupported formula'):
                math_text.render(f'${tex}$')


class MarkdownTest(unittest.TestCase):
    def setUp(self):
        self.render = math_text.install(MarkdownIt('commonmark', {'html': True}).enable(['table'])).render

    def test_formulas_in_bold_lists_and_tables(self):
        for text in (r'- **$O(N \log N)$ - Sort:** text', '| A |\n|---|\n| **$O(N^2)$** |', '1. Is it $O(N)$, or $O(1)$?'):
            with self.subTest(text):
                html = self.render(text)
                self.assertIn('role="math"', html)
                self.assertEqual(raw_formulas(html), [])

    def test_prices_code_and_escapes_are_left_alone(self):
        for text in ('From $5 to $3.', '50 × $0.062 = $46.50/day', '`$O(N)$`', '```\n$O(N)$\n```', r'\$O(N)\$', '"$first, $second"'):
            with self.subTest(text):
                self.assertNotIn('role="math"', self.render(text))

    def test_the_site_renderer_has_the_rule(self):
        self.assertIn('<sup>2</sup>', build.MD.render('$O(N^2)$'))


class PageCheckTest(unittest.TestCase):
    CHAPTER = 'Cost is $O(N^2)$, not $O(N)$. Code: `$O(1)$`\n\n```\n$O(2)$\n```\n'

    def check(self, html):
        return problems({'a': html}, {'a': self.CHAPTER})[0]

    def test_a_correct_page_passes(self):
        self.assertEqual(chapter_formulas(self.CHAPTER), ['O(N^2)', 'O(N)'])
        self.assertEqual(problems({'a': build.MD.render(self.CHAPTER)}, {'a': self.CHAPTER}), ([], 2))

    def test_raw_lost_repeated_and_changed_formulas_are_found(self):
        good, one = build.MD.render(self.CHAPTER), math_text.render('$O(N)$')
        self.assertIn('raw text', self.check(MarkdownIt('commonmark').render(self.CHAPTER))[0])
        self.assertIn('1 times and on the page 0', self.check(good.replace(one, ''))[0])
        self.assertIn('1 times and on the page 2', self.check(good.replace(one, one * 2))[0])
        self.assertEqual(len(self.check(good.replace('data-tex="O(N)"', 'data-tex="O(K)"'))), 2)

    def test_raw_text_is_found_on_pages_without_a_chapter_too(self):
        self.assertEqual(len(problems({'home': '<p>It is $O(N)$ and \\(x\\).</p>'}, {})[0]), 1)
        self.assertEqual(raw_formulas('<p>$5 to $3</p><pre>$O(N)$</pre><p>O(N²)</p>'), [])


if __name__ == '__main__':
    unittest.main()
