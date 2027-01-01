"""Raw formulas must be counted exactly, and prices and code must not be mistaken for them."""
import unittest

from check_math import formulas, problems


class FormulaTest(unittest.TestCase):
    def test_raw_formulas_are_found(self):
        for text in ('$O(N)$', '$O(N^2)$', r'$1000 \times N$', r'$$ \frac{a}{b} $$', r'\(x\)', '$&lt; 2s$'):
            with self.subTest(text):
                self.assertEqual(len(formulas(f'<p>Work is {text}.</p>')), 1)

    def test_prices_code_and_rendered_math_are_not_formulas(self):
        for text in ('<p>From $5 to $3.</p>', '<p>50 × $0.062 = $46.50/day</p>', '<pre><code>"$a$b" \\log</code></pre>',
                     '<p><code>$O(N)$</code></p>', '<math><mi>O</mi></math>', '<p>O(N²)</p>'):
            with self.subTest(text):
                self.assertEqual(formulas(text), [])

    def test_the_known_list_is_exact(self):
        known = {'a': 2}
        self.assertEqual(problems({'a': ['$x$', '$y$']}, known), [])
        self.assertIn('3 raw formulas, 2 known', problems({'a': ['$x$'] * 3}, known)[0])
        self.assertIn('1 raw formulas, 0 known', problems({'a': ['$x$'] * 2, 'b': ['$x$']}, known)[0])
        self.assertIn('Update OPEN', problems({}, known)[0])


if __name__ == '__main__':
    unittest.main()
