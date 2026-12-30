# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The shade drawn behind a popup covers the whole window in the enhanced design, wherever its column starts."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import declared, stylesheet


class ShadeTests(SimpleTestCase):

    def test_the_shade_is_pinned_to_the_four_sides_of_the_window(self):
        rules = stylesheet('enhanced.css')
        for prop, value in (('position', 'fixed'), ('inset', '0'), ('width', 'auto'), ('height', 'auto')):
            with self.subTest(prop=prop):
                self.assertEqual((value, True), declared(rules, 'html.fm-enhanced #blanket', prop))
