"""A link to a wrong but existing page must fail, and a label without a reviewed meaning must not be guessed."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import check_destinations
from check_destinations import Mapping, Site, Target

MAPPING = {
    'site_pages': {'': 'Home'},
    'topics': {
        'android': {'title': 'Android', 'phases': [
            {'phase': 'Phase 1 — Speed', 'chapters': {'android/performance/anrs': 'Application Not Responding (ANR)', 'android/performance/jank': 'Jank'}},
            {'phase': 'Phase 2 — Compose', 'chapters': {'android/compose/stability': 'Compose Stability', 'android/compose/logging': 'Logging (Compose)'}}]},
        'observability': {'title': 'Observability', 'phases': [
            {'phase': 'Phase 1 — Signals', 'chapters': {'observability/logging': 'Logging', 'observability/slos': 'SLOs & Targets'}}]}},
    'labels': {'ANR': 'android/performance/anrs', 'ANRs': 'android/performance/anrs', 'slow frames budget': 'android/performance/jank # Budget'},
    'pages': {},
    'review': [],
}
SECTIONS = {'android/performance/jank': ['Overview', 'Budget']}


def link(to, label, section=''):
    return f'<a href="/base/{to}/{"#" + section if section else ""}">{label}</a>'


class DestinationsTest(unittest.TestCase):
    def check(self, text='', page='android/performance/jank', mapping=None, replace=(), catalog=None, drop=None, only=None):
        """Build a small correct site, put `text` on one page, apply replacements and check it."""
        mapping = mapping or MAPPING
        reviewed = Mapping(copy.deepcopy(mapping))
        with tempfile.TemporaryDirectory() as folder:
            dist = Path(folder)
            for name, title in reviewed.titles.items():
                if name == drop:
                    continue
                topic, body = name.split('/')[0], [f'<h1>{title}</h1>']
                if name:
                    body.insert(0, '<a class="skip" href="#main">Skip to lesson</a><main id="main">')
                    body.append(f'<div class="breadcrumbs">{link(topic, reviewed.topics[topic]["title"])}</div>')
                if name in reviewed.topics:
                    order, phases = reviewed.order[name], reviewed.topics[name]['phases']
                    cards = []
                    for i, phase in enumerate(phases, 1):
                        label = f'<span>Phase {i}</span><strong>{phase["phase"].split("— ")[1]}</strong><span>{len(phase["chapters"])} chapters · Start this phase →</span>'
                        cards.append(link(next(iter(phase['chapters'])), label))
                    body.append(f'<div class="path-actions">{link(order[0], "Start with " + reviewed.titles[order[0]] + " →")}<a href="#path-phases">Choose a phase</a></div>'
                                f'<section id="path-phases"><h2>Choose</h2><ol class="path-phase-grid">{"".join(cards)}</ol></section>')
                elif name:
                    order = reviewed.order[topic]
                    at = order.index(name)
                    steps = [link(order[at - 1], f'<small>Previous lesson</small>← {reviewed.titles[order[at - 1]]}')] if at else []
                    steps.append(link(order[at + 1], f'<small>Next lesson</small>{reviewed.titles[order[at + 1]]} →') if at + 1 < len(order)
                                 else link(topic, f'<small>Review the path</small>Explore {reviewed.topics[topic]["title"]} phases →'))
                    for heading in SECTIONS.get(name, ['Overview']):
                        body.append(f'<h2 id="{heading.lower()}">{heading}</h2><nav class="page-outline"><a href="#{heading.lower()}">{heading}</a></nav>')
                    body.append(f'<nav class="chapter-navigation">{"".join(steps)}</nav>')
                if name:
                    body.append(f'<footer class="lesson-footer">{link(topic, reviewed.topics[topic]["title"] + " learning path")}</footer>')
                html = f'<html><body data-base="/base/">{"".join(body)}{text if name == page else ""}</body></html>'
                for old, new in replace:
                    if only in (None, name):
                        html = html.replace(old, new)
                file = dist / name / 'index.html'
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(html)
            topics = [{'slug': slug, 'title': topic['title'], 'chapters': [{'path': c + '.md', 'title': t, 'section': p['phase']} for p in topic['phases'] for c, t in p['chapters'].items()]}
                      for slug, topic in reviewed.topics.items()]
            if catalog:
                catalog(topics)
            (dist / 'nav-data.js').write_text(f'window.PLAYBOOK_CATALOG = {json.dumps(topics)};')
            return Site(dist, '/base/', reviewed).check()

    def problems(self, *args, **kwargs):
        return sorted(self.check(*args, **kwargs)['problems'])

    def test_a_correct_site_passes_and_every_link_is_counted(self):
        result = self.check(link('android/performance/anrs', 'ANR'))
        self.assertEqual((result['problems'], result['unreviewed']), ({}, {}))
        self.assertEqual(result['counts']['matched'], result['counts']['links'])

    def test_an_anr_link_to_a_wrong_but_existing_chapter_fails(self):
        for label in ('ANR', 'ANRs', '<code>anrs.md</code>', '../../android/performance/anrs.md', 'Application Not Responding (ANR)'):
            with self.subTest(label):
                self.assertEqual(self.check(link('android/performance/anrs', label))['problems'], {})
                found = self.problems(link('android/compose/stability', label))
                self.assertEqual(len(found), 1)
                self.assertIn('leads to android/compose/stability, not android/performance/anrs', found[0])

    def test_key_navigation_to_a_wrong_page_fails(self):
        wrong = 'href="/base/observability/slos/"'
        for name, page, old in (('breadcrumb', 'android/performance/jank', 'breadcrumbs"><a href="/base/android/"'), ('footer', 'android/performance/jank', 'lesson-footer"><a href="/base/android/"'),
                                ('previous or next', 'android/performance/anrs', 'chapter-navigation"><a href="/base/android/performance/jank/"'), ('start button', 'android', 'path-actions"><a href="/base/android/performance/anrs/"'),
                                ('phase card', 'android', 'path-phase-grid"><a href="/base/android/performance/anrs/"')):
            with self.subTest(name):
                found = self.problems(replace=[(old, old.split('href=')[0] + wrong)], only=page)
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith(name + ' link'), found)
                self.assertIn('leads to observability/slos, not android', found[0])

    def test_navigation_labels_must_be_what_the_mapping_says(self):
        for old, new in (('>Android learning path<', '>Kotlin learning path<'), ('<strong>Speed</strong>', '<strong>Startup</strong>'), ('Start with Application', 'Begin with Application'), ('2 chapters · Start', '3 chapters · Start')):
            with self.subTest(new):
                self.assertTrue(all('is not what the mapping has for this page' in p for p in self.problems(replace=[(old, new)])))
                self.assertTrue(self.problems(replace=[(old, new)]))

    def test_sections_are_compared_by_their_heading(self):
        jank = 'android/performance/jank'
        self.assertEqual(self.check(link(jank, 'Slow frames budget', 'budget'), 'observability/slos')['problems'], {})
        self.assertIn('leads to android/performance/jank # Overview, not android/performance/jank # Budget', self.problems(link(jank, 'slow frames budget', 'overview'), 'observability/slos')[0])
        self.assertIn('leads to android/performance/jank, not android/performance/jank # Budget', self.problems(link(jank, 'slow frames budget'), 'observability/slos')[0])
        self.assertIn('outline link "Budget" leads to android/performance/jank # Overview', self.problems(replace=[('<a href="#budget">', '<a href="#overview">')])[0])

    def test_labels_without_one_reviewed_meaning_are_listed_and_not_guessed(self):
        result = self.check(link('android/compose/stability', 'read more') + link('observability/logging', 'logging') + link('android/performance/anrs', 'ANR', 'overview'))
        self.assertEqual(result['problems'], {})
        self.assertEqual(sorted(result['unreviewed']), ['"ANR" leads to the right chapter, android/performance/anrs, but its section "Overview" has no entry',
                                                        '"logging" leads to observability/logging', '"read more" leads to android/compose/stability'])

    def test_only_an_unreviewed_section_may_differ_in_chrome(self):
        plan = self.check(link('android/performance/anrs', 'ANR', 'overview') + link('android/performance/anrs', 'ANRs') + link('android/performance/jank', 'slow frames budget', 'budget'))['plan']
        allowed = {c['label']: c['anySection'] for c in plan if c['place'] == 'text'}
        self.assertEqual(allowed, {'ANR': True, 'ANRs': False, 'slow frames budget': False})
        self.assertEqual([c['label'] for c in plan if c.get('anySection')], ['ANR'])

    def test_the_site_name_leads_to_the_home_page(self):
        name = 'learn how it works<strong>engineering playbook</strong></a>'
        self.assertEqual(self.problems('<a class="brand" href="/base/">' + name), [])
        for wrong in ('#overview', '/base/android/'):
            with self.subTest(wrong):
                found = self.problems(f'<a class="brand" href="{wrong}">' + name)
                self.assertEqual(len(found), 1)
                self.assertIn('brand link', found[0])

    def test_a_page_entry_settles_an_ambiguous_label_in_reading_order(self):
        mapping = {**MAPPING, 'pages': {'android/performance/jank': {'Logging': ['android/compose/logging', 'observability/logging']}}}
        first, second = link('android/compose/logging', 'Logging'), link('observability/logging', 'Logging')
        self.assertEqual(self.check(first + second, mapping=mapping)['problems'], {})
        self.assertEqual(len(self.problems(second + first, mapping=mapping)), 2)
        self.assertEqual(len(self.check(first + second + second, mapping=mapping)['unreviewed']), 1)

    def test_a_link_for_human_review_is_not_counted_as_matched_but_may_not_move(self):
        mapping = {**MAPPING, 'review': [{'page': 'android/performance/jank', 'label': 'targets', 'goes_to': 'observability/slos', 'why': 'Vague.'}]}
        result = self.check(link('observability/slos', 'targets'), mapping=mapping)
        self.assertEqual((result['problems'], result['counts']['review'], result['counts']['links'] - result['counts']['matched']), ({}, 1, 1))
        self.assertIn('leads to observability/logging, not observability/slos', self.problems(link('observability/logging', 'targets'), mapping=mapping)[0])

    def test_entries_that_match_no_link_must_be_removed(self):
        for extra in ({'pages': {'android/performance/jank': {'old label': 'observability/slos'}}}, {'review': [{'page': 'android', 'label': 'old label', 'goes_to': 'observability', 'why': 'Vague.'}]}):
            self.assertIn('matches no link', self.problems(mapping={**MAPPING, **extra})[0])

    def test_the_topic_list_is_checked(self):
        def swap(topics):
            topics[0]['chapters'][0]['path'], topics[0]['chapters'][1]['path'] = topics[0]['chapters'][1]['path'], topics[0]['chapters'][0]['path']
        found = self.problems(catalog=swap)
        self.assertTrue(any('"Application Not Responding (ANR)" under "Phase 1 — Speed" leads to android/performance/jank' in p for p in found), found)
        self.assertTrue(any('does not list the mapped chapters in order' in p for p in self.problems(catalog=lambda t: t[0]['chapters'].reverse())))

    def test_new_missing_and_renamed_pages_are_reported(self):
        self.assertIn('observability/slos is in the mapping but not built', self.problems(drop='observability/slos'))
        self.assertIn('the page title is "Frames", not "Jank"', self.problems(replace=[('<h1>Jank</h1>', '<h1>Frames</h1>')]))

    def test_the_mapping_must_be_consistent(self):
        for change, message in (({'labels': {'ANR': 'android/performance/anr'}}, 'is not a page in the mapping'), ({'labels': {'ANR': 'android', 'anr': 'android'}}, 'listed twice'),
                                ({'pages': {'nowhere': {'x': 'android'}}}, 'is not in the mapping'), ({'review': [{'page': 'android', 'label': 'x', 'goes_to': 'android'}]}, 'has no reason')):
            with self.assertRaisesRegex(ValueError, message):
                Mapping({**copy.deepcopy(MAPPING), **change})

    def test_each_destination_and_every_anr_link_is_opened_for_real(self):
        plan = self.check(link('android/performance/anrs', 'ANR') * 3 + link('android/performance/jank', 'Budget', 'budget'))['plan']
        self.assertTrue(all(c['land'] for c in plan if c['to'] == 'android/performance/anrs'))
        goals = {(c['to'], c['section']) for c in plan if c['to'] != c['page']}
        self.assertEqual(goals, {(c['to'], c['section']) for c in plan if c['land'] and c['to'] != c['page']})
        self.assertLess(sum(c['land'] for c in plan), len(plan))


class ReviewedMappingTest(unittest.TestCase):
    """The real mapping, without a built site."""
    mapping = Mapping(json.loads(check_destinations.MAPPING.read_text()))

    def test_every_anr_label_means_the_anr_chapter(self):
        for page, label in (('leadership/staff-engineering-capstones', 'ANRs'), ('kotlin', 'ANR'), ('android/performance/jank', 'anrs.md'),
                            ('engineering-fundamentals/sync-vs-async', '../android/performance/anrs.md'), ('android', 'Application Not Responding (ANR)')):
            self.assertEqual(self.mapping.expect(page, 'text', label)[0], Target('android/performance/anrs'), label)
        self.assertEqual(self.mapping.titles['android/performance/anrs'], 'Application Not Responding (ANR)')

    def test_titles_are_those_of_the_chapters(self):
        for page, title in self.mapping.titles.items():
            if page.split('/')[0] in self.mapping.topics:
                first = next(line for line in (check_destinations.ROOT / f'{page}.md').read_text().splitlines() if line.startswith('# '))
                self.assertEqual(first[2:].replace('`', '').replace('*', '').strip(), title)


if __name__ == '__main__':
    unittest.main()
