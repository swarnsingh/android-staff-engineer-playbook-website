"""The link check must find dead links, and must not call a page broken only because it blocks robots."""
import tempfile
import unittest
from pathlib import Path

import check_links
from check_links import classify

ICONS = '<link rel="icon" href="/base/icon.svg"><link rel="apple-touch-icon" href="/base/icon.svg">'


class InternalLinksTest(unittest.TestCase):
    def check(self, body, head=ICONS, css='', catalog='[]', repository=('kotlin.md',)):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            dist = root / 'dist'
            (dist / 'other').mkdir(parents=True)
            (dist / 'index.html').write_text(f'<html><head>{head}</head><body>{body}</body></html>')
            (dist / 'other/index.html').write_text(f'<html><head>{ICONS}</head><body><h2 id="there">There</h2></body></html>')
            (dist / 'icon.svg').write_text('<svg/>')
            (dist / 'site.css').write_text(css)
            (dist / 'nav-data.js').write_text(f'window.PLAYBOOK_CATALOG = {catalog};')
            for name in repository:
                (root / name).write_text('# Chapter')
            return check_links.Site(dist, '/base/', root).check()

    def problems(self, *args, **kwargs):
        return list(self.check(*args, **kwargs)[1])

    def test_working_links_pass(self):
        counts, problems = self.check('<h2 id="here">Here</h2><a href="#here">a</a><a href="/base/other/">b</a><a href="other/#there">c</a>'
                                      '<a href="/base/other">d</a><a href="mailto:a@b.example">e</a><a href="https://example.com/x">f</a>')
        self.assertEqual(problems, {})
        self.assertEqual((counts['in-page'], counts['external'], counts['pages']), (1, 1, 2))

    def test_dead_section_links_are_found_on_this_page_and_on_others(self):
        found = self.problems('<i data-id="gone"></i><a href="#gone">a</a><a href="/base/other/#gone">b</a>')
        self.assertEqual(found, ['/base/#gone: the page has no such section', '/base/other/#gone: the page has no such section'])

    def test_missing_pages_files_and_links_outside_the_site_are_found(self):
        found = self.problems('<a href="/base/nowhere/">a</a><img src="/base/gone.png"><a href="/other/">b</a>', css='a{background:url("gone.woff2")}')
        self.assertEqual(found, ['/base/gone.png: no such page or file', '/base/gone.woff2: no such page or file',
                                 '/base/nowhere/: no such page or file', '/other/: outside the site base /base/'])

    def test_topic_list_links_are_checked(self):
        found = self.problems('', catalog='[{"chapters":[{"path":"kotlin/gone.md","rendered":true}]}]')
        self.assertEqual(found, ['/base/kotlin/gone/: no such page or file'])

    def test_every_page_needs_both_icons(self):
        self.assertEqual(self.problems('', head='<link rel="icon" href="/base/icon.svg">'), ['page without a site icon'])

    def test_chapter_sources_must_be_public_and_exist(self):
        private = 'https://github.com/swarnsingh/android-staff-engineer-playbook/blob/abc/kotlin.md'
        self.assertEqual(self.problems(f'<a href="{private}">a</a>'), [private + ': opens a private repository'])
        self.assertEqual(self.problems(f'<a href="{check_links.PUBLIC_COPY}kotlin.md">a</a>'), [])
        self.assertEqual(self.problems(f'<a href="{check_links.PUBLIC_COPY}gone.md">a</a>'),
                         [check_links.PUBLIC_COPY + 'gone.md: this repository has no such file'])

    def test_the_build_stops_on_a_problem(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'index.html').write_text(ICONS + '<a href="#gone">a</a>')
            with self.assertRaisesRegex(ValueError, 'no such section'):
                check_links.require(folder, '/')


class ExternalVerdictTest(unittest.TestCase):
    URL = 'https://docs.example/guide'

    def verdict(self, status, body='<title>Guide</title>', final=None, fragments=()):
        return classify(status, self.URL, final or self.URL, body, fragments)[0]

    def test_only_a_missing_page_is_broken(self):
        self.assertEqual([self.verdict(s) for s in (404, 410)], ['broken', 'broken'])
        self.assertEqual([self.verdict(s) for s in (401, 403, 429)], ['blocked'] * 3)
        self.assertEqual([self.verdict(s) for s in (None, 500, 503)], ['unreachable'] * 3)

    def test_a_robot_check_is_blocked_even_when_it_answers_200(self):
        self.assertEqual(self.verdict(200, "<title>Making sure you&#39;re not a bot!</title>"), 'blocked')

    def test_a_missing_page_that_answers_200_is_suspect(self):
        self.assertEqual(self.verdict(200, '<title>Page not found</title>'), 'suspect')
        self.assertEqual(self.verdict(200, final='https://docs.example/'), 'suspect')
        self.assertEqual(self.verdict(200, final='https://docs.example/new-guide'), 'ok')

    def test_sections(self):
        body = '<title>Guide</title><h2 id="user-content-one">1</h2><a name="two"></a><h3 id="add(Set&lt;byte[]&gt;, int)">3</h3>'
        self.assertEqual(self.verdict(200, body, fragments=('one', 'two', 'add(Set%3Cbyte%5B%5D%3E,%20int)', 'L10-L20', ':~:text=x')), 'ok')
        self.assertEqual(self.verdict(200, body, fragments=('three',)), 'anchor')

    def test_a_bad_answer_is_confirmed_before_it_counts(self):
        answers = iter([(404, self.URL, ''), (200, self.URL, '<title>Guide</title>')])
        rows = check_links.check_external({self.URL + '#a': ['/']}, get=lambda *_: next(answers), pause=0)
        self.assertEqual([(r['url'], r['verdict']) for r in rows], [(self.URL, 'anchor')])

    def outcome(self, *statuses):
        """The verdict for a page that gives these answers in turn (None: no answer), and how many were requested."""
        asked = []

        def get(url, want_body):
            status = statuses[len(asked)]
            asked.append(status)
            return (status, url, '<title>Guide</title>') if status else (None, None, 'timed out')
        row, = check_links.check_external({self.URL: ['/']}, get=get, pause=0)
        return row['verdict'], len(asked)

    def test_one_missing_answer_after_a_temporary_failure_is_not_proof(self):
        for temporary in (503, 429, None):
            with self.subTest(temporary):
                self.assertEqual(self.outcome(temporary, 404, 200), ('ok', 3))
                self.assertEqual(self.outcome(temporary, 404, 503), ('unreachable', 3))
        self.assertEqual(self.outcome(404, 503, 200), ('ok', 3))
        self.assertEqual(self.outcome(429, 429, 404), ('unreachable', 3))

    def test_two_missing_answers_confirm_a_broken_link(self):
        for statuses in ((404, 404), (410, 404), (503, 404, 404), (None, 404, 410), (404, 503, 404)):
            with self.subTest(statuses):
                self.assertEqual(self.outcome(*statuses), ('broken', len(statuses)))

    def test_other_bad_answers_are_still_confirmed_once(self):
        self.assertEqual(self.outcome(503, 503), ('unreachable', 2))
        self.assertEqual(self.outcome(403, 403), ('blocked', 2))


if __name__ == '__main__':
    unittest.main()
