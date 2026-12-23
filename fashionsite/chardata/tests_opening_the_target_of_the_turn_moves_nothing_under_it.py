# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The target and ally boost boxes of the spells page open over the turn, out of the flow, so nothing under them moves."""
import os
import re

from django.test import SimpleTestCase

HERE = os.path.dirname(os.path.abspath(__file__))


def _read(*path):
    with open(os.path.join(HERE, *path), encoding='utf-8') as handle:
        return handle.read()


class TheBoxesOpenOverTheTurnTests(SimpleTestCase):

    def test_both_boxes_are_out_of_the_flow_and_the_panel_lets_them_show(self):
        page = _read('templates', 'chardata', 'spells.html')
        for box in ('best-combo-picker', 'best-combo-boosts'):
            self.assertRegex(page, r'<div class="best-combo-picker[^"]*" id="%s"' % box)
        rules = _read('static', 'chardata', 'spells.css')
        own, = re.findall(r'^\.best-combo-picker \{([^}]*)\}', rules, re.M)
        self.assertIn('position: absolute;', own)
        self.assertRegex(rules, r'#best-combo:has\(\.best-combo-picker:not\(\[hidden\]\)\) \{\s*overflow: visible;')

    def test_a_press_outside_closes_them(self):
        page = _read('templates', 'chardata', 'spells.html')
        self.assertIn("$(event.target).closest('.best-combo-picker, .best-combo-target').length", page)
