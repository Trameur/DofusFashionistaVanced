# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The buttons above a Wakfu build keep their focus ring in the enhanced design."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import declared, rule_order, stylesheet


class WakfuBuildButtonFocusTests(SimpleTestCase):

    def test_the_focused_button_declares_the_ring_over_the_flat_look(self):
        sheet = stylesheet('wakfu-solution.css')
        flat = 'html.fm-enhanced .wakfu-hero .fm-sol-actions .button-generic:not(.wakfu-main-action)'
        focused = 'html.fm-enhanced .wakfu-hero .fm-sol-actions .button-generic:focus-visible'
        self.assertEqual(('none', True), declared(sheet, flat, 'box-shadow'))
        self.assertEqual(('var(--fm-ring)', True), declared(sheet, focused, 'box-shadow'))
        self.assertLess(rule_order(sheet, flat)[0], rule_order(sheet, focused)[0])
