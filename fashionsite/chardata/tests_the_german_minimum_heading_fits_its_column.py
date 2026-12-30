# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The long German word for a minimum gets a wider column and no letter spacing in the setup table of the Atelier design."""
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import stylesheet

BLOCK = 'html.fm-modern .setup-atelier.setup-new #setup-preview-block '


class GermanMinimumHeadingTests(SimpleTestCase):

    def widths(self, selector):
        found = [rule['declarations']['grid-template-columns'][0] for rule in stylesheet('modern-setup.css')
                 if selector in rule['selectors'] and 'grid-template-columns' in rule['declarations']
                 and 'max-width' not in (rule['media'] or '')]
        self.assertTrue(found, selector)
        return [int(size) for size in re.findall(r'(\d+)px', found[-1])]

    def test_the_minimum_takes_its_room_from_the_weight(self):
        for part in ('.wm-head', '.wm-row'):
            with self.subTest(part=part):
                usual, german = self.widths(BLOCK + part), self.widths(BLOCK + part + ':lang(de)')
                self.assertGreaterEqual(german[-1], 76)
                self.assertEqual(sum(usual), sum(german))

    def test_the_heading_has_no_letter_spacing(self):
        self.assertIn('0', [rule['declarations']['letter-spacing'][0] for rule in stylesheet('modern-setup.css')
                            if BLOCK + '.wm-head:lang(de)' in rule['selectors'] and 'letter-spacing' in rule['declarations']])
