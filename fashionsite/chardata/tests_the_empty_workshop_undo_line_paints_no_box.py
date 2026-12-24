# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The undo line of the workshop stays rendered while it has nothing to say, for the screen readers, but paints no box in any design."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import matching, stylesheet

LINE = '#ws-undo-status:empty'
PAINTED = ('padding', 'border', 'background', 'box-shadow', 'outline')


class TheEmptyWorkshopUndoLinePaintsNoBoxTests(SimpleTestCase):

    def test_what_the_box_designs_force_is_reset_on_the_empty_line(self):
        reset = matching(stylesheet('workshop.css'), LINE)
        self.assertEqual(1, len(reset))
        forced = {}
        for name in ('modern.css', 'enhanced.css'):
            for rule in stylesheet(name):
                if any(selector.endswith(' .brown-box') for selector in rule['selectors']):
                    for prop, (_value, important) in rule['declarations'].items():
                        forced[prop] = forced.get(prop, False) or important
        for prop in PAINTED:
            with self.subTest(prop=prop):
                self.assertIn(prop, forced)
                value, important = reset[0]['declarations'][prop]
                self.assertIn(value, ('0', 'none'))
                self.assertTrue(important or not forced[prop])

    def test_the_empty_line_is_not_taken_out_of_the_page(self):
        for rule in matching(stylesheet('workshop.css'), LINE):
            self.assertNotIn('display', rule['declarations'])
            self.assertNotIn('visibility', rule['declarations'])
