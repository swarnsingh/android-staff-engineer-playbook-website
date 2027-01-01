"""Phase cards must lead to their phase, chapter sources must be public, and the site icon must match the brand colours."""
import json
import unittest

import build
import check_links


class PhaseLinkTest(unittest.TestCase):
    PATHS = ['security/auth-on-mobile.md', 'security/key-management.md']

    def test_card_jumps_to_a_phase_heading_that_is_on_the_page(self):
        article = '<h3 id="phase-2--identity-and-keys">Phase 2 — Identity and keys</h3>'
        self.assertEqual(build.phase_link('Phase 2 — Identity and keys', self.PATHS, article),
                         ('#phase-2--identity-and-keys', 'View sequence'))

    def test_card_opens_the_first_chapter_when_there_is_no_phase_heading(self):
        article = '<h2 id="guided-reading-sequence">Guided Reading Sequence</h2>'
        self.assertEqual(build.phase_link('Phase 2 — Identity and keys', self.PATHS, article),
                         (build.route(self.PATHS[0]), 'Start this phase'))


class SourceLinkTest(unittest.TestCase):
    def test_chapter_source_links_open_the_public_copy(self):
        for path in ('kotlin.md', 'security/auth-on-mobile.md'):
            self.assertEqual(build.source_url(path), check_links.PUBLIC_COPY+path)


class SiteIconTest(unittest.TestCase):
    def test_icon_uses_the_light_accent_colours(self):
        tokens = json.loads((build.DESIGN/'tokens.json').read_text())['color']['tokens']
        light = {t['name']: t['value']['light'] for t in tokens if t['name'] in ('accent', 'on-accent')}
        icon = (build.DESIGN/'icons/icon.svg').read_text()
        self.assertIn(f'fill="{light["accent"]}"', icon)
        self.assertIn(f'stroke="{light["on-accent"]}"', icon)

    def test_every_page_template_links_icons_that_exist(self):
        for template in ('templates/reader.html', 'templates/home.html', 'design-system/gallery.html'):
            source = (build.WEB/template).read_text()
            for name in ('icon.svg', 'icon-32.png', 'icon-180.png'):
                with self.subTest(template=template, icon=name):
                    self.assertIn(name+'"', source)
                    self.assertTrue((build.DESIGN/'icons'/name).is_file())


if __name__ == '__main__':
    unittest.main()
