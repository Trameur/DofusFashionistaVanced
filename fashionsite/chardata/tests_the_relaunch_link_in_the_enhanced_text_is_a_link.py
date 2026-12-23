# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""In the Enhanced design the relaunch word inside a sentence of the build page is a link, and the button below stays one."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import ENHANCED_DESIGNS, chain_of, stylesheet, winning

LINK = ((('html', {}), ('p', {'class': 'text fm-sol-explain fm-card'})), 'a', {'class': 'rerun-button'})
BUTTON = ((('html', {}), ('div', {'class': 'fm-sol-rerun-row'})), 'a',
          {'class': 'submit-button button-generic rerun-button'})


class TheRelaunchLinkInTheEnhancedTextIsALinkTests(SimpleTestCase):

    def test_the_link_has_no_box_and_the_button_keeps_it(self):
        sheets = [('enhanced.css', stylesheet('enhanced.css'))]
        for design, classes in ENHANCED_DESIGNS.items():
            for prop, value in (('background', 'none'), ('padding', '0'), ('display', 'inline')):
                with self.subTest(design=design, prop=prop):
                    self.assertEqual(value, winning(sheets, chain_of(*LINK, classes), prop, 390)[0])
                    self.assertNotEqual(value, winning(sheets, chain_of(*BUTTON, classes), prop, 390)[0])
